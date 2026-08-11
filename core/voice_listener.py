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

class VoiceListener(QThread):
    finished = Signal(str)
    error = Signal(str)
    volume_changed = Signal(float)
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.recording = True
        aai.settings.api_key = ConfigManager.get_api_key("ASSEMBLYAI_API_KEY")
        
    def run(self):
        logger.info("VoiceListener started recording (PTT).")
        try:
            chunk = 1024
            sample_format = pyaudio.paInt16
            channels = 1
            fs = 44100
            
            p = pyaudio.PyAudio()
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
            p.terminate()
            
            logger.info("Recording stopped. Sending to AssemblyAI...")
            
            wav_io = io.BytesIO()
            wf = wave.open(wav_io, 'wb')
            wf.setnchannels(channels)
            wf.setsampwidth(p.get_sample_size(sample_format))
            wf.setframerate(fs)
            wf.writeframes(b''.join(frames))
            wf.close()
            
            temp_path = "temp_recording.wav"
            with open(temp_path, "wb") as f:
                f.write(wav_io.getvalue())
                
            config = aai.TranscriptionConfig(language_detection=True)
            transcriber = aai.Transcriber()
            transcript = transcriber.transcribe(temp_path, config=config)
            
            if transcript.error:
                self.error.emit(transcript.error)
            else:
                text = transcript.text or ""
                logger.info(f"AssemblyAI Recognized: {text}")
                self.finished.emit(text)
                
            if os.path.exists(temp_path):
                os.remove(temp_path)
                
        except Exception as e:
            logger.error(f"VoiceListener error: {e}")
            self.error.emit(str(e))
            
    def stop_recording(self):
        self.recording = False
