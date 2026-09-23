import os
import io
from fastapi import FastAPI, UploadFile, File, Form
from fastapi.responses import JSONResponse, FileResponse
from fastapi.middleware.cors import CORSMiddleware
import assemblyai as aai
from PIL import Image
import edge_tts
from dotenv import load_dotenv

from utils.config import ConfigManager
from ai.gemini_client import GeminiClient

load_dotenv()

app = FastAPI(title="Clicky Web API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize Config so API keys are available
# Ensure keys are loaded (ConfigManager loads from .env internally if initialized properly)
aai.settings.api_key = ConfigManager.get_api_key("ASSEMBLYAI_API_KEY")

gemini_client = None

@app.on_event("startup")
def startup_event():
    global gemini_client
    gemini_client = GeminiClient()

@app.post("/api/voice")
async def process_voice(audio: UploadFile = File(...)):
    """Receives audio file, transcribes with AssemblyAI, returns text."""
    try:
        temp_audio_path = "temp_web_audio.webm"
        with open(temp_audio_path, "wb") as f:
            content = await audio.read()
            f.write(content)

        config = aai.TranscriptionConfig(language_detection=True)
        transcriber = aai.Transcriber()
        transcript = transcriber.transcribe(temp_audio_path, config=config)
        
        if os.path.exists(temp_audio_path):
            os.remove(temp_audio_path)
            
        if transcript.error:
            return JSONResponse(status_code=500, content={"error": transcript.error})
            
        return {"text": transcript.text}
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})

@app.post("/api/vision")
async def process_vision(
    image: UploadFile = File(...),
    question: str = Form(...)
):
    """Receives image and question, asks Gemini."""
    try:
        image_content = await image.read()
        pil_img = Image.open(io.BytesIO(image_content)).convert("RGB")
        
        response = gemini_client.ask_screen_question(pil_img, question)
        return response
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})

@app.post("/api/tts")
async def process_tts(text: str = Form(...)):
    """Receives text, returns generated TTS audio file."""
    try:
        output_file = "temp_web_tts.mp3"
        voice = "en-US-AvaMultilingualNeural"
        communicate = edge_tts.Communicate(text, voice, rate="+15%")
        await communicate.save(output_file)
        
        return FileResponse(output_file, media_type="audio/mpeg", headers={"Content-Disposition": f"attachment; filename={output_file}"})
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})
