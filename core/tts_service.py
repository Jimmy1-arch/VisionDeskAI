"""
core/tts_service.py

Manages Text-To-Speech (TTS) playback using pyttsx3 in a background thread so the UI remains responsive.
"""

import asyncio
import io
import re
import threading
import time
import random
import pygame
import edge_tts
import miniaudio
import numpy as np
import aiohttp
import ssl
import socket
from PySide6.QtCore import QObject, Signal
from utils.logger import setup_logger

# Monkey-patch aiohttp to globally disable SSL verification for edge-tts
# This fixes "CERTIFICATE_VERIFY_FAILED" caused by self-signed certs (e.g., Zscaler/Firewalls)
# We also force IPv4 to prevent intermittent "getaddrinfo failed" errors with IPv6.
_orig_init = aiohttp.TCPConnector.__init__
def _patched_init(self, *args, **kwargs):
    kwargs['ssl'] = False
    kwargs['family'] = socket.AF_INET
    _orig_init(self, *args, **kwargs)
aiohttp.TCPConnector.__init__ = _patched_init

logger = setup_logger("TTSService")

class TTSService(QObject):
    volume_changed = Signal(float)
    finished = Signal()
    started = Signal()

    def __init__(self):
        super().__init__()
        pygame.mixer.init()
        self._current_task = None
        self._simulating = False
        self._rms_values = []
        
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
            
        import re
        if re.search(r'[\u0D00-\u0D7F]', text):
            voice = "ml-IN-SobhanaNeural"
            
        logger.info(f"Speaking (Voice: {voice}): '{text[:50]}...'")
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
        """Sync RMS volume changes with the UI waveform animation while speaking."""
        while self._is_active:
            if pygame.mixer.music.get_busy() and self._rms_values:
                pos_ms = pygame.mixer.music.get_pos()
                if pos_ms >= 0:
                    # Each RMS window is 50ms (0.05 seconds)
                    index = pos_ms // 50
                    if index < len(self._rms_values):
                        vol = self._rms_values[index]
                    else:
                        vol = 0.0
                else:
                    vol = 0.0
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
            first_sentence = True
            
            # Start volume simulation for the waveform animation
            threading.Thread(target=self._simulate_volume, daemon=True).start()
            
            audio_queue = asyncio.Queue()
            
            async def producer():
                for sentence in sentences:
                    clean_tts = re.sub(r'[\*\#\_•\-\`]', '', sentence).strip()
                    if not clean_tts:
                        continue
                    communicate = edge_tts.Communicate(clean_tts, voice, rate="+15%")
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
                    
                # Decode audio data and generate RMS values for sync FIRST
                try:
                    decoded = miniaudio.decode(audio_data)
                    samples = np.array(decoded.samples, dtype=np.int16)
                    # 50ms chunks for sync
                    chunk_size = int(decoded.sample_rate * 0.05) * decoded.nchannels
                    sentence_rms = []
                    
                    if chunk_size > 0:
                        for i in range(0, len(samples), chunk_size):
                            chunk = samples[i:i+chunk_size]
                            if len(chunk) > 0:
                                # Simple RMS
                                rms = np.sqrt(np.mean(chunk.astype(np.float32)**2))
                                # Normalize slightly boosted so it looks good (max is 32768)
                                norm_rms = min(1.0, (rms / 32768.0) * 3.0)
                                sentence_rms.append(norm_rms)
                except Exception as e:
                    logger.error(f"Failed to calculate audio RMS: {e}")
                    sentence_rms = []

                # Wait for the previous sentence to finish playing
                while pygame.mixer.music.get_busy() and self._is_active:
                    await asyncio.sleep(0.01)
                    
                if not self._is_active:
                    break

                self._rms_values = sentence_rms

                # Play the new sentence immediately
                audio_io = io.BytesIO(audio_data)
                pygame.mixer.music.load(audio_io)
                pygame.mixer.music.play()
                
                if first_sentence:
                    self.started.emit()
                    first_sentence = False
                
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

    def speak_stream_start(self, voice: str = "en-US-AvaMultilingualNeural", is_local: bool = False):
        self.stop()
        self._is_active = True
        
        async def init_queue():
            self._sentence_queue = asyncio.Queue()
            
        asyncio.run_coroutine_threadsafe(init_queue(), self._loop).result()
        self._current_task = asyncio.run_coroutine_threadsafe(self._speak_stream_coro(voice), self._loop)

    def speak_stream_append(self, sentence: str):
        if self._is_active and sentence.strip():
            import re
            if re.search(r'[\u0D00-\u0D7F]', sentence):
                pass
            asyncio.run_coroutine_threadsafe(self._sentence_queue.put(sentence.strip()), self._loop)
            
    def speak_stream_end(self):
        if self._is_active:
            asyncio.run_coroutine_threadsafe(self._sentence_queue.put(None), self._loop)

    async def _speak_stream_coro(self, voice: str):
        try:
            first_sentence = True
            threading.Thread(target=self._simulate_volume, daemon=True).start()
            audio_queue = asyncio.Queue()
            
            async def producer():
                while self._is_active:
                    sentence = await self._sentence_queue.get()
                    if sentence is None:
                        await audio_queue.put(None)
                        break
                        
                    clean_tts = re.sub(r'[\*\#\_•\-\`]', '', sentence).strip()
                    if not clean_tts:
                        continue
                        
                    audio_data = b""
                    retries = 3
                    for attempt in range(retries):
                        communicate = edge_tts.Communicate(clean_tts, voice, rate="+15%")
                        try:
                            async for chunk in communicate.stream():
                                if not self._is_active:
                                    break
                                if chunk["type"] == "audio":
                                    audio_data += chunk["data"]
                            
                            # If we successfully got audio, break out of retry loop
                            if audio_data:
                                break
                        except Exception as e:
                            logger.error(f"TTS Stream Error on attempt {attempt+1}: {e}")
                            if attempt < retries - 1:
                                await asyncio.sleep(0.5)
                        
                    if audio_data:
                        await audio_queue.put(audio_data)
                        
            producer_task = asyncio.create_task(producer())
            
            while self._is_active:
                audio_data = await audio_queue.get()
                if audio_data is None:
                    break
                    
                try:
                    decoded = miniaudio.decode(audio_data)
                    samples = np.array(decoded.samples, dtype=np.int16)
                    chunk_size = int(decoded.sample_rate * 0.05) * decoded.nchannels
                    sentence_rms = []
                    if chunk_size > 0:
                        for i in range(0, len(samples), chunk_size):
                            chunk = samples[i:i+chunk_size]
                            if len(chunk) > 0:
                                rms = np.sqrt(np.mean(chunk.astype(np.float32)**2))
                                norm_rms = min(1.0, (rms / 32768.0) * 3.0)
                                sentence_rms.append(norm_rms)
                except Exception as e:
                    logger.error(f"Failed to calculate audio RMS: {e}")
                    sentence_rms = []

                while pygame.mixer.music.get_busy() and self._is_active:
                    await asyncio.sleep(0.01)
                    
                if not self._is_active:
                    break
                    
                self._rms_values = sentence_rms

                try:
                    audio_io = io.BytesIO(audio_data)
                    pygame.mixer.music.load(audio_io)
                    pygame.mixer.music.play()
                    
                    if first_sentence:
                        self.started.emit()
                        first_sentence = False
                except Exception as e:
                    logger.error(f"Failed to play audio chunk: {e}")
                    continue
                
            while pygame.mixer.music.get_busy() and self._is_active:
                await asyncio.sleep(0.05)
                
            producer_task.cancel()
            
        except asyncio.CancelledError:
            logger.info("TTS Task cancelled due to barge-in.")
        except Exception as e:
            logger.error(f"TTS Error: {e}")
        finally:
            self._is_active = False
            self.volume_changed.emit(0.0)
            self.finished.emit()

# EOF
