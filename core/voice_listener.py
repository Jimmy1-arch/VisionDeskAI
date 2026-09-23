"""
core/voice_listener.py

Records audio from the microphone and sends it to AssemblyAI for high-accuracy speech-to-text transcription.
"""

import os
import wave
import io
import pyaudio
import assemblyai as aai
from PySide6.QtCore import QThread, Signal
from utils.logger import setup_logger
from utils.config import ConfigManager

logger = setup_logger("VoiceListener")

# Cache PyAudio instance globally to avoid the multi-second initialization lag on Windows
_pyaudio_instance = None
def get_pyaudio():
    global _pyaudio_instance
    if _pyaudio_instance is None:
        _pyaudio_instance = pyaudio.PyAudio()
    return _pyaudio_instance

class VoiceListener(QThread):
    finished = Signal(str)
    audio_finished = Signal(bytes)
    error = Signal(str)
    volume_changed = Signal(float)
    
    def __init__(self, parent=None, is_local_mode=False):
        super().__init__(parent)
        self.recording = True
        self.is_local_mode = is_local_mode
        aai.settings.api_key = ConfigManager.get_api_key("ASSEMBLYAI_API_KEY")
        
    def run(self):
        logger.info("VoiceListener started recording (PTT).")
        try:
            chunk = 1024
            sample_format = pyaudio.paInt16
            channels = 1
            fs = 16000
            
            p = get_pyaudio()
            stream = p.open(format=sample_format,
                            channels=channels,
                            rate=fs,
                            frames_per_buffer=chunk,
                            input=True)
                            
            frames = []
            while self.recording:
                data = stream.read(chunk, exception_on_overflow=False)
                frames.append(data)
                
                try:
                    import audioop
                    rms = audioop.rms(data, 2)
                    vol = min(1.0, rms / 8000.0)
                    self.volume_changed.emit(vol)
                except Exception:
                    pass
                
            stream.stop_stream()
            stream.close()
            # Do NOT terminate p because we reuse it for the next recording
            
            wav_io = io.BytesIO()
            wf = wave.open(wav_io, 'wb')
            wf.setnchannels(channels)
            wf.setsampwidth(p.get_sample_size(sample_format))
            wf.setframerate(fs)
            wf.writeframes(b''.join(frames))
            wf.close()
            
            if self.is_local_mode:
                logger.info("Local Mode: Transcribing audio with faster-whisper...")
                try:
                    from faster_whisper import WhisperModel
                    import tempfile
                    
                    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tf:
                        tf.write(wav_io.getvalue())
                        temp_path = tf.name
                        
                    model = WhisperModel("base", device="cpu", compute_type="int8")
                    segments, info = model.transcribe(temp_path, beam_size=5)
                    text = "".join(segment.text for segment in segments)
                    os.remove(temp_path)
                    
                    logger.info(f"Local transcript: {text}")
                    if text.strip():
                        self.finished.emit(text)
                    else:
                        self.error.emit("Could not hear anything clearly.")
                except Exception as ex:
                    logger.error(f"Local transcription error: {ex}")
                    self.error.emit("Failed to transcribe locally.")
            else:
                self.audio_finished.emit(wav_io.getvalue())
                
                
        except Exception as e:
            logger.error(f"VoiceListener error: {e}")
            self.error.emit(str(e))
            
    def stop_recording(self):
        self.recording = False
