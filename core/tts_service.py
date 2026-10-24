"""
core/tts_service.py

Manages Text-To-Speech (TTS) playback using edge-tts with gapless hardware audio queueing
via pygame.mixer.Channel to eliminate breaks, gaps, and audio stuttering.
Supports instant, glitch-free barge-in interruption.
"""

import asyncio
import io
import threading
import time
import re
import socket
import numpy as np
import miniaudio
import pygame
import edge_tts
import aiohttp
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

def prepare_text_for_voice(text: str) -> str:
    """
    Cleans and prepares text for edge-tts:
    - Strips LaTeX math, backslashes, and delimiters so TTS never says 'backslash'.
    - Converts math/unit symbols (e.g. m/s², ≈, ±, ×, °) into natural spoken English words.
    - Removes spaces after periods (e.g. '. ' -> '.') to eliminate unnatural voice pauses and breaks.
    - Strips markdown asterisks, headings, and bullet symbols that shouldn't be read.
    """
    if not text:
        return ""
        
    if "[[YT_SUGGESTIONS_HTML]]" in text:
        text = text.split("[[YT_SUGGESTIONS_HTML]]")[0]

    from ai.response_cleaner import clean_response
    t = clean_response(text)
    
    # 1. Convert units and scientific notations to natural spoken words
    t = re.sub(r'\bm/s[²2]\b', 'meters per second squared', t, flags=re.IGNORECASE)
    t = re.sub(r'\bm/s\b', 'meters per second', t, flags=re.IGNORECASE)
    t = re.sub(r'\bkm/h\b', 'kilometers per hour', t, flags=re.IGNORECASE)
    t = re.sub(r'\bcm/s\b', 'centimeters per second', t, flags=re.IGNORECASE)
    
    # 2. Convert mathematical symbols to spoken words
    t = t.replace('²', ' squared')
    t = t.replace('³', ' cubed')
    t = t.replace('×', ' times ')
    t = t.replace('·', ' times ')
    t = t.replace('≈', ' approximately ')
    t = t.replace('±', ' plus or minus ')
    t = t.replace('≤', ' less than or equal to ')
    t = t.replace('≥', ' greater than or equal to ')
    t = t.replace('≠', ' not equal to ')
    t = t.replace('°C', ' degrees Celsius ')
    t = t.replace('°F', ' degrees Fahrenheit ')
    t = t.replace('°', ' degrees ')
    t = t.replace('%', ' percent ')
    t = t.replace('÷', ' divided by ')
    
    # 3. Strip markdown formatting
    t = re.sub(r'\*+', '', t)
    t = re.sub(r'(?m)^#{1,6}\s+', '', t)
    t = re.sub(r'(?m)^\s*[•\-\*]\s*', '', t)
    
    # 4. Strip stray non-speech symbols that confuse voice synthesis
    for char in ['`', '~', '^', '_', '{', '}', '|', '<', '>', '$']:
        t = t.replace(char, ' ')
        
    # 5. Absolutely ensure ZERO backslashes remain
    t = t.replace('\\', ' ')
    
    # 6. Remove space after periods to prevent edge-tts from inserting an unnatural pause/break
    t = re.sub(r'\.\s+', '.', t)
    # Normalize spaces
    t = re.sub(r'\s+', ' ', t).strip()
    return t


# Smart sentence splitter that protects abbreviations, decimals, and numbered lists
def smart_split_sentences(text: str) -> list[str]:
    if not text or not text.strip():
        return []
    t = text.strip()
    
    # 1. Protect decimals (e.g., 3.14 -> 3<DOT>14)
    t = re.sub(r'(\d+)\.(\d+)', r'\1<DOT>\2', t)
    
    # 2. Protect numbered lists (e.g., '1. ' or '1.' -> '1: ')
    t = re.sub(r'(?:^|(?<=\s))(\d+)\.\s+', r'\1: ', t)
    
    # 3. Protect common abbreviations
    for abbr in ['e.g.', 'i.e.', 'vs.', 'etc.', 'Mr.', 'Mrs.', 'Ms.', 'Dr.', 'Prof.']:
        t = t.replace(abbr, abbr.replace('.', '<DOT>'))
    
    # 4. Split on sentence terminals followed by space, newline, or capital letter
    raw_parts = re.split(r'([.!?\n]+\s*)', t)
    sentences = []
    curr = ""
    for p in raw_parts:
        curr += p
        if re.search(r'[.!?\n]+', curr):
            cleaned = curr.replace('<DOT>', '.').strip()
            if cleaned:
                sentences.append(cleaned)
            curr = ""
    if curr.strip():
        cleaned = curr.replace('<DOT>', '.').strip()
        if cleaned:
            sentences.append(cleaned)
            
    # Combine tiny fragments only if previous didn't end with terminal punctuation
    merged = []
    for s in sentences:
        words = s.split()
        if merged and len(words) < 2 and not re.search(r'[.!?:]$', merged[-1]):
            merged[-1] = merged[-1] + "." + s.lstrip('. ')
        else:
            merged.append(s)
            
    return merged if merged else [text.strip()]


class TTSService(QObject):
    volume_changed = Signal(float)
    finished = Signal()
    started = Signal()

    def __init__(self):
        super().__init__()
        # Initialize pygame mixer with native Edge-TTS sample rate (24000Hz) and stable buffer
        try:
            if pygame.mixer.get_init():
                pygame.mixer.quit()
        except Exception:
            pass
        try:
            pygame.mixer.init(frequency=24000, size=-16, channels=2, buffer=2048)
        except Exception as e:
            logger.warning(f"Failed to init mixer with 24000Hz, falling back to default: {e}")
            pygame.mixer.init()

        self._channel = pygame.mixer.Channel(0)
        self._current_task = None
        self._is_active = False
        self._rms_values = []
        self._rms_index = 0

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
        Plays as a single continuous, unbroken audio track.
        """
        self.stop()
        clean_text = prepare_text_for_voice(text)
        if not clean_text:
            self.finished.emit()
            return

        if re.search(r'[\u0D00-\u0D7F]', clean_text):
            voice = "ml-IN-SobhanaNeural"

        logger.info(f"Speaking (Voice: {voice}): '{clean_text[:50]}...'")
        self._is_active = True
        self._current_task = asyncio.run_coroutine_threadsafe(
            self._speak_continuous_coro(clean_text, voice), self._loop
        )

    def stop(self):
        """Immediately interrupt playback (barge-in) and cancel active synthesis."""
        self._is_active = False
        if self._channel.get_busy():
            self._channel.stop()

        if self._current_task and not self._current_task.done():
            self._current_task.cancel()
            self._current_task = None

        self.volume_changed.emit(0.0)

    def is_speaking(self):
        return self._is_active and self._channel.get_busy()

    # ─────────────────── Full Text (Continuous Mode) ───────────────────

    async def _speak_continuous_coro(self, text: str, voice: str):
        """Synthesize the entire text as one seamless stream for maximum naturalness."""
        try:
            communicate = edge_tts.Communicate(text, voice, rate="+15%")
            audio_data = b""
            async for chunk in communicate.stream():
                if not self._is_active:
                    return
                if chunk["type"] == "audio":
                    audio_data += chunk["data"]

            if not audio_data or not self._is_active:
                return

            # Compute RMS for volume animation
            self._compute_rms(audio_data)
            threading.Thread(target=self._run_rms_tracker, daemon=True).start()

            # Play audio seamlessly on dedicated channel
            sound = pygame.mixer.Sound(io.BytesIO(audio_data))
            self._channel.play(sound)
            self.started.emit()

            # Wait until playback naturally completes
            while self._channel.get_busy() and self._is_active:
                await asyncio.sleep(0.03)

            if self._is_active:
                self.volume_changed.emit(0.0)
                self.finished.emit()

        except asyncio.CancelledError:
            logger.info("TTS continuous task cancelled (barge-in).")
        except Exception as e:
            logger.error(f"TTS Continuous Error: {e}")
        finally:
            self._is_active = False

    def _pyttsx3_worker(self, text: str) -> bytes:
        """Offline fallback voice synthesis using pyttsx3."""
        import pyttsx3, tempfile, os
        engine = pyttsx3.init()
        engine.setProperty('rate', 170)
        with tempfile.NamedTemporaryFile(suffix='.wav', delete=False) as f:
            tmp_path = f.name
        try:
            engine.save_to_file(text, tmp_path)
            engine.runAndWait()
            with open(tmp_path, 'rb') as f:
                return f.read()
        except Exception as e:
            logger.error(f"pyttsx3 synthesis error: {e}")
            return b""
        finally:
            if os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except Exception:
                    pass

    async def _synthesize_local_fallback(self, text: str) -> pygame.mixer.Sound | None:
        """Synthesizes text into a pygame.mixer.Sound using local engine."""
        try:
            wav_bytes = await self._loop.run_in_executor(None, self._pyttsx3_worker, text)
            if wav_bytes and self._is_active:
                sound = pygame.mixer.Sound(io.BytesIO(wav_bytes))
                self._loop.run_in_executor(None, self._compute_rms, wav_bytes)
                return sound
        except Exception as e:
            logger.error(f"Failed to create fallback sound: {e}")
        return None

    # ─────────────────── Streaming Mode (Gapless Channel Queue) ───────────────────

    async def _prewarm(self, voice: str):
        """Pre-warm DNS and TLS connection to Microsoft Edge-TTS in background."""
        try:
            communicate = edge_tts.Communicate('.', voice, rate="+15%", connect_timeout=3, receive_timeout=5)
            async for chunk in communicate.stream():
                if chunk["type"] == "audio":
                    break
        except Exception:
            pass

    def speak_stream_start(self, voice: str = "en-US-AvaMultilingualNeural", is_local: bool = False):
        """Initialize streaming TTS queue with background connection pre-warming."""
        self.stop()
        self._is_active = True
        self._is_local = is_local

        async def init_queue():
            self._sentence_queue = asyncio.Queue()

        asyncio.run_coroutine_threadsafe(init_queue(), self._loop).result()
        self._current_task = asyncio.run_coroutine_threadsafe(
            self._speak_stream_gapless_coro(voice), self._loop
        )
        # Pre-warm Edge-TTS Ava voice connection in background while AI is generating
        asyncio.run_coroutine_threadsafe(self._prewarm(voice), self._loop)

    def speak_stream_append(self, sentence: str):
        """Append incoming sentence chunk to the speech stream."""
        if self._is_active and sentence and sentence.strip():
            clean_s = prepare_text_for_voice(sentence)
            if clean_s:
                asyncio.run_coroutine_threadsafe(
                    self._sentence_queue.put(clean_s), self._loop
                )

    def speak_stream_end(self):
        """Signal end of streaming sentences."""
        if self._is_active:
            asyncio.run_coroutine_threadsafe(
                self._sentence_queue.put(None), self._loop
            )

    async def _speak_stream_gapless_coro(self, voice: str):
        """
        Gapless streaming playback with sequential downloading and pipelined FIFO queuing.
        Uses pygame.mixer.Channel.queue() to load the next sound ahead in hardware,
        ensuring 0ms silence between sentences.
        """
        try:
            pending_tasks_queue = asyncio.Queue()
            audio_queue = asyncio.Queue()
            # Semaphore(1) ensures only 1 active WebSocket connects at a time, preventing Bing rate-limiting/timeouts
            fetch_semaphore = asyncio.Semaphore(1)

            async def fetch_audio(text_chunk: str) -> pygame.mixer.Sound | None:
                if not self._is_active or not text_chunk.strip():
                    return None

                audio_data = b""
                retries = 2
                async with fetch_semaphore:
                    for attempt in range(retries):
                        if not self._is_active:
                            return None
                        try:
                            communicate = edge_tts.Communicate(
                                text_chunk, voice, rate="+15%",
                                connect_timeout=3, receive_timeout=12
                            )
                            async for chunk in communicate.stream():
                                if not self._is_active:
                                    return None
                                if chunk["type"] == "audio":
                                    audio_data += chunk["data"]
                            if audio_data:
                                break
                        except Exception as ex:
                            logger.warning(f"TTS fetch retry {attempt+1}: {ex}")
                            if attempt < retries - 1:
                                await asyncio.sleep(0.1)

                if audio_data and self._is_active:
                    try:
                        sound = pygame.mixer.Sound(io.BytesIO(audio_data))
                        self._loop.run_in_executor(None, self._compute_rms, audio_data)
                        return sound
                    except Exception as ex:
                        logger.error(f"Failed to create sound from audio chunk: {ex}")

                # If Edge-TTS timed out or failed, fallback to local pyttsx3 to guarantee 0 audio gaps
                if not audio_data and self._is_active:
                    logger.info(f"Edge-TTS timed out for '{text_chunk[:30]}...', playing via local voice fallback")
                    try:
                        return await self._synthesize_local_fallback(text_chunk)
                    except Exception as ex:
                        logger.error(f"Local voice fallback failed: {ex}")
                return None

            # Producer task: reads incoming text chunks and queues fetch tasks
            async def producer():
                while self._is_active:
                    sentence = await self._sentence_queue.get()
                    if sentence is None:
                        await pending_tasks_queue.put(None)
                        break

                    clean_sentence = prepare_text_for_voice(sentence)
                    if not clean_sentence:
                        continue

                    # If chunk is reasonable length (<= 250 chars), synthesize directly
                    if len(clean_sentence) <= 250:
                        sub_sentences = [clean_sentence]
                    else:
                        sub_sentences = smart_split_sentences(clean_sentence)

                    for sub in sub_sentences:
                        if not self._is_active:
                            break
                        clean_sub = prepare_text_for_voice(sub)
                        if not clean_sub:
                            continue
                        task = asyncio.create_task(fetch_audio(clean_sub))
                        await pending_tasks_queue.put(task)

            # Distributor task: awaits tasks in strict FIFO order and queues ready sounds
            async def distributor():
                while self._is_active:
                    task = await pending_tasks_queue.get()
                    if task is None:
                        await audio_queue.put(None)
                        break
                    sound = await task
                    if sound and self._is_active:
                        await audio_queue.put(sound)

            producer_task = asyncio.create_task(producer())
            distributor_task = asyncio.create_task(distributor())
            first_sound = True

            threading.Thread(target=self._run_rms_tracker, daemon=True).start()

            # Consumer: plays sound immediately or queues ahead in hardware
            while self._is_active:
                sound = await audio_queue.get()
                if sound is None:
                    break

                if not self._is_active:
                    break

                if not self._channel.get_busy():
                    # Channel is idle -> play immediately
                    self._channel.play(sound)
                    if first_sound:
                        self.started.emit()
                        first_sound = False
                else:
                    # Channel is already playing a sound -> queue this sound in hardware
                    self._channel.queue(sound)

                    # Wait until the active sound transitions to the queued sound
                    while self._channel.get_queue() is not None and self._is_active:
                        await asyncio.sleep(0.015)

            # Wait for remaining audio in channel to finish
            while self._channel.get_busy() and self._is_active:
                await asyncio.sleep(0.02)

            producer_task.cancel()
            distributor_task.cancel()

            # Emit finished only if completed naturally without barge-in
            if self._is_active:
                self.volume_changed.emit(0.0)
                self.finished.emit()

        except asyncio.CancelledError:
            logger.info("TTS streaming task cancelled (barge-in).")
        except Exception as e:
            logger.error(f"TTS Streaming Error: {e}")
        finally:
            self._is_active = False

    # ─────────────────── RMS Volume Animation ───────────────────

    def _compute_rms(self, audio_data: bytes):
        try:
            decoded = miniaudio.decode(audio_data)
            samples = np.array(decoded.samples, dtype=np.int16)
            chunk_size = int(decoded.sample_rate * 0.05) * decoded.nchannels
            if chunk_size > 0:
                for i in range(0, len(samples), chunk_size):
                    chunk = samples[i:i + chunk_size]
                    if len(chunk) > 0:
                        rms = np.sqrt(np.mean(chunk.astype(np.float32) ** 2))
                        norm_rms = min(1.0, (rms / 32768.0) * 3.0)
                        self._rms_values.append(norm_rms)
        except Exception:
            pass

    def _run_rms_tracker(self):
        """Smoothly emit RMS levels for visual waveform animation while playing."""
        try:
            while self._is_active:
                if pygame.mixer.get_init() and self._channel.get_busy():
                    if self._rms_index < len(self._rms_values):
                        vol = self._rms_values[self._rms_index]
                        self._rms_index += 1
                    else:
                        vol = 0.35  # Subtle fallback movement if buffer ended
                else:
                    vol = 0.0

                self.volume_changed.emit(vol)
                time.sleep(0.05)
        except Exception:
            pass
        finally:
            try:
                self.volume_changed.emit(0.0)
            except Exception:
                pass
