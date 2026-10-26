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
import wave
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

def _trim_audio_data(audio_data: bytes) -> bytes:
    """
    Trims leading and trailing dead silence produced by edge-tts (which adds ~1000ms trailing silence).
    Keeps 35ms of natural acoustic decay, returning clean WAV bytes so transitions have zero pauses.
    """
    if not audio_data:
        return audio_data
    try:
        decoded = miniaudio.decode(audio_data)
        samples = np.array(decoded.samples, dtype=np.int16)
        threshold = 300
        non_silent = np.where(np.abs(samples) > threshold)[0]
        if len(non_silent) == 0:
            return audio_data

        pad_start = int(decoded.sample_rate * 0.02 * decoded.nchannels)
        first = max(0, non_silent[0] - pad_start)

        pad_end = int(decoded.sample_rate * 0.035 * decoded.nchannels)
        last = min(len(samples), non_silent[-1] + pad_end)

        trimmed_samples = samples[first:last]
        buf = io.BytesIO()
        with wave.open(buf, 'wb') as wf:
            wf.setnchannels(decoded.nchannels)
            wf.setsampwidth(2)
            wf.setframerate(decoded.sample_rate)
            wf.writeframes(trimmed_samples.tobytes())
        buf.seek(0)
        return buf.getvalue()
    except Exception as e:
        logger.warning(f"Audio trim fallback to raw bytes: {e}")
        return audio_data

def prepare_text_for_voice(text: str) -> str:
    """
    Cleans and prepares text for edge-tts:
    - Strips LaTeX math, backslashes, and delimiters so TTS never says 'backslash'.
    - Converts math/unit symbols (e.g. m/s², ≈, ±, ×, °) into natural spoken English words.
    - Replaces identifier dot notation (e.g. 'nums.length' -> 'nums dot length') to avoid sentence breaks.
    - Softens mid-text sentence breaks between words to natural commas (e.g. 'word. Word' -> 'word, Word')
      to create a rapid, unbroken, continuous flow without abrupt pauses or cadence drops.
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
    
    # 6. Protect common abbreviations & decimals before flow smoothing
    t = re.sub(r'(\d+)\.(\d+)', r'\1<DECIMAL>\2', t)
    for abbr in ['e.g.', 'i.e.', 'vs.', 'etc.', 'mr.', 'mrs.', 'ms.', 'dr.', 'prof.']:
        t = re.sub(re.escape(abbr), abbr.replace('.', '<ABBR>'), t, flags=re.IGNORECASE)

    # 7. Convert dot-notation identifiers (e.g. nums.length, main.py, model.fit) to "dot"
    t = re.sub(r'(\b[A-Za-z_][A-Za-z0-9_]*)\.([A-Za-z_][A-Za-z0-9_]*)', r'\1 dot \2', t)

    # 8. Soften mid-text sentence breaks between words into natural commas
    # Eliminates abrupt sentence-drop stops and sudden pauses between "word. Word" or "word. word"
    t = re.sub(r'([A-Za-z0-9\)])\.\s+([A-Za-z0-9\(])', r'\1, \2', t)

    # Restore protected decimals and abbreviations
    t = t.replace('<DECIMAL>', '.').replace('<ABBR>', '.')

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

    def play_file(self, file_path: str) -> bool:
        """
        Instantly plays a pre-cached local audio file (e.g. startup greeting)
        with zero network latency and full volume/animation tracking.
        """
        import os
        if not os.path.exists(file_path):
            return False
        try:
            self.stop()
            with open(file_path, 'rb') as f:
                trimmed_audio = f.read()
            if not trimmed_audio:
                return False

            self._is_active = True
            self._compute_rms(trimmed_audio)
            threading.Thread(target=self._run_rms_tracker, daemon=True).start()

            sound = pygame.mixer.Sound(io.BytesIO(trimmed_audio))
            self._channel.play(sound)
            self.started.emit()

            async def _wait_finish():
                while self._channel.get_busy() and self._is_active:
                    await asyncio.sleep(0.02)
                if self._is_active:
                    self.volume_changed.emit(0.0)
                    self.finished.emit()
                    self._is_active = False

            asyncio.run_coroutine_threadsafe(_wait_finish(), self._loop)
            return True
        except Exception as e:
            logger.error(f"Failed to play cached audio file: {e}")
            return False

    def is_speaking(self):
        return self._is_active and self._channel.get_busy()

    # ─────────────────── Full Text (Continuous Mode) ───────────────────

    async def _speak_continuous_coro(self, text: str, voice: str):
        """Synthesize the entire text as one seamless stream for maximum naturalness."""
        try:
            communicate = edge_tts.Communicate(text, voice, rate="+25%")
            audio_data = b""
            async for chunk in communicate.stream():
                if not self._is_active:
                    return
                if chunk["type"] == "audio":
                    audio_data += chunk["data"]

            if not audio_data or not self._is_active:
                return

            trimmed_audio = _trim_audio_data(audio_data)

            # Compute RMS for volume animation
            self._compute_rms(trimmed_audio)
            threading.Thread(target=self._run_rms_tracker, daemon=True).start()

            # Play audio seamlessly on dedicated channel
            sound = pygame.mixer.Sound(io.BytesIO(trimmed_audio))
            self._channel.play(sound)
            self.started.emit()

            # Wait until playback naturally completes
            while self._channel.get_busy() and self._is_active:
                await asyncio.sleep(0.02)

            if self._is_active:
                self.volume_changed.emit(0.0)
                self.finished.emit()

        except asyncio.CancelledError:
            logger.info("TTS continuous task cancelled (barge-in).")
        except Exception as e:
            logger.error(f"TTS Continuous Error: {e}")
            if self._is_active:
                try:
                    logger.info("Falling back to local pyttsx3 voice for continuous speech...")
                    sound = await self._synthesize_local_fallback(text)
                    if sound and self._is_active:
                        self._channel.play(sound)
                        self.started.emit()
                        while self._channel.get_busy() and self._is_active:
                            await asyncio.sleep(0.02)
                        if self._is_active:
                            self.volume_changed.emit(0.0)
                            self.finished.emit()
                except Exception as ex:
                    logger.error(f"Local voice fallback failed: {ex}")
        finally:
            self._is_active = False

    def _pyttsx3_worker(self, text: str) -> bytes:
        """Offline fallback voice synthesis using pyttsx3."""
        import pyttsx3, tempfile, os
        engine = pyttsx3.init()
        engine.setProperty('rate', 195)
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
                trimmed_wav = _trim_audio_data(wav_bytes)
                sound = pygame.mixer.Sound(io.BytesIO(trimmed_wav))
                self._loop.run_in_executor(None, self._compute_rms, trimmed_wav)
                return sound
        except Exception as e:
            logger.error(f"Failed to create fallback sound: {e}")
        return None

    # ─────────────────── Streaming Mode (Gapless Channel Queue) ───────────────────

    async def _prewarm(self, voice: str):
        """Pre-warm DNS and TLS connection to Microsoft Edge-TTS in background."""
        try:
            communicate = edge_tts.Communicate('.', voice, rate="+25%", connect_timeout=3, receive_timeout=5)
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
            # Semaphore(2) allows pre-fetching the next chunk in parallel while playing
            fetch_semaphore = asyncio.Semaphore(2)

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
                                text_chunk, voice, rate="+25%",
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
                                await asyncio.sleep(0.05)

                if audio_data and self._is_active:
                    try:
                        trimmed_audio = _trim_audio_data(audio_data)
                        sound = pygame.mixer.Sound(io.BytesIO(trimmed_audio))
                        self._loop.run_in_executor(None, self._compute_rms, trimmed_audio)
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
                pending_buffer = []
                is_first_chunk = True
                while self._is_active:
                    sentence = await self._sentence_queue.get()
                    if sentence is None:
                        # Flush any remaining buffered text
                        if pending_buffer:
                            combined = " ".join(pending_buffer).strip()
                            clean_combined = prepare_text_for_voice(combined)
                            if clean_combined and self._is_active:
                                task = asyncio.create_task(fetch_audio(clean_combined))
                                await pending_tasks_queue.put(task)
                        await pending_tasks_queue.put(None)
                        break

                    clean_sentence = prepare_text_for_voice(sentence)
                    if not clean_sentence:
                        continue

                    pending_buffer.append(clean_sentence)
                    total_words = sum(len(s.split()) for s in pending_buffer)
                    min_words = 6 if is_first_chunk else 8
                    if total_words < min_words:
                        # Buffer small fragments so they don't produce tiny audio clips with gaps
                        continue

                    is_first_chunk = False
                    combined_chunk = " ".join(pending_buffer).strip()
                    pending_buffer = []

                    if len(combined_chunk) <= 350:
                        sub_sentences = [combined_chunk]
                    else:
                        sub_sentences = smart_split_sentences(combined_chunk)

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
                        await asyncio.sleep(0.008)

            # Wait for remaining audio in channel to finish
            while self._channel.get_busy() and self._is_active:
                await asyncio.sleep(0.015)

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
