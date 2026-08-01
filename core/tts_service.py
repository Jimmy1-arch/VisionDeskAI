import asyncio
import io
import threading
import time
import random
import pygame
import edge_tts
from PySide6.QtCore import QObject, Signal
from utils.logger import setup_logger

logger = setup_logger("TTSService")

class TTSService(QObject):
    volume_changed = Signal(float)
    finished = Signal()

    def __init__(self):
        super().__init__()
        pygame.mixer.init()
        self._current_task = None
        self._simulating = False
        
        # Dedicated event loop for async TTS network requests
        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self._start_loop, daemon=True)
        self._thread.start()

    def _start_loop(self):
        asyncio.set_event_loop(self._loop)
        self._loop.run_forever()

    def speak(self, text: str, voice: str = "en-US-AvaMultilingualNeural"):
        """
        Synthesize text and play it completely in-memory using edge-tts.
        Instantly stops any currently playing audio (barge-in).
        """
        self.stop()
        if not text.strip():
            self.finished.emit()
            return
            
        logger.info(f"Speaking: '{text[:50]}...'")
        self._current_task = asyncio.run_coroutine_threadsafe(self._speak_coro(text, voice), self._loop)

    def stop(self):
        """Immediately interrupt playback and cancel any active TTS request."""
        self._is_active = False
        if pygame.mixer.music.get_busy():
            pygame.mixer.music.stop()
            
        if self._current_task and not self._current_task.done():
            self._current_task.cancel()
            self._current_task = None
            
        self.volume_changed.emit(0.0)

    def is_speaking(self):
        return self._is_active

    def _split_sentences(self, text: str):
        import re
        parts = re.split(r'([.!?\n]+)', text)
        sentences = []
        for i in range(0, len(parts) - 1, 2):
            sentence = (parts[i] + parts[i+1]).strip()
            if sentence:
                sentences.append(sentence)
        if len(parts) % 2 != 0 and parts[-1].strip():
            sentences.append(parts[-1].strip())
        return sentences if sentences else [text]

    def _simulate_volume(self):
        """Simulate RMS volume changes for the UI waveform animation while speaking."""
        while self._is_active:
            if pygame.mixer.music.get_busy():
                vol = random.uniform(0.3, 0.8)
            else:
                vol = 0.0
            self.volume_changed.emit(vol)
            time.sleep(0.05)
            
        self.volume_changed.emit(0.0)
        self.finished.emit()

    async def _speak_coro(self, text: str, voice: str):
        try:
            sentences = self._split_sentences(text)
            self._is_active = True
            
            # Start volume simulation for the waveform animation
            threading.Thread(target=self._simulate_volume, daemon=True).start()
            
            audio_queue = asyncio.Queue()
            
            async def producer():
                for sentence in sentences:
                    if not self._is_active:
                        break
                        
                    communicate = edge_tts.Communicate(sentence, voice, rate="+15%")
                    audio_data = b""
                    
                    try:
                        async for chunk in communicate.stream():
                            if not self._is_active:
                                break
                            if chunk["type"] == "audio":
                                audio_data += chunk["data"]
                    except Exception as e:
                        logger.error(f"TTS Stream Error: {e}")
                        
                    if audio_data:
                        await audio_queue.put(audio_data)
                
                # Signal the consumer that we're done
                await audio_queue.put(None)
                        
            producer_task = asyncio.create_task(producer())
            
            while self._is_active:
                audio_data = await audio_queue.get()
                if audio_data is None:
                    break
                    
                # Wait for the previous sentence to finish playing
                while pygame.mixer.music.get_busy() and self._is_active:
                    await asyncio.sleep(0.01)
                    
                if not self._is_active:
                    break

                # Play the new sentence immediately
                audio_io = io.BytesIO(audio_data)
                pygame.mixer.music.load(audio_io)
                pygame.mixer.music.play()
                
            # Wait for the final sentence to finish playing
            while pygame.mixer.music.get_busy() and self._is_active:
                await asyncio.sleep(0.05)
                
            producer_task.cancel()
            
        except asyncio.CancelledError:
            logger.info("TTS Task cancelled due to barge-in.")
        except Exception as e:
            logger.error(f"TTS Error: {e}")
        finally:
            self._is_active = False

# EOF
