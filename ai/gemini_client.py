"""
ai/gemini_client.py

Client wrapper for communicating with the Google Gemini API.
Handles resizing images, constructing multi-modal prompts, and sending requests.
"""
import os
from PIL import Image
from pydantic import BaseModel
from typing import List, Optional
from google import genai
from google.genai import types
from ai.prompts import SYSTEM_PROMPT
from ai.parser import parse_ai_response
from utils.config import ConfigManager
from utils.logger import setup_logger

class AIResponseSchema(BaseModel):
    spoken_explanation: str
    user_query: Optional[str] = None
    application: str
    page: str
    answer: str
    target: Optional[str]
    target_coordinates: List[int]
    screen_region: str
    is_task_complete: bool
    is_loading: bool
    copied_text: Optional[str]
    confidence: float

logger = setup_logger("GeminiClient")

class GeminiClient:
    """
    Manages API interactions with Google Gemini.
    """
    def __init__(self):
        api_key = ConfigManager.get_api_key("GEMINI_API_KEY")
        if not api_key:
            logger.error("GEMINI_API_KEY not found in configuration.")
        self.client = genai.Client(api_key=api_key)
        self.model_name = ConfigManager.get_api_key("GEMINI_MODEL") or "gemini-3.5-flash"

    def ask_screen_question(self, image: Image.Image, question: str, current_task: str = None, previous_instruction = None, is_red_mode: bool = False, active_app: str = None, audio_bytes: bytes = None, stream_callback=None, conversation_history: list = None) -> dict:
        """
        Takes a screenshot (or webcam frame) and a user question, constructs a specialized
        prompt depending on the current mode and history, and fetches a response.
        Returns a dictionary containing the parsed JSON response.
        """
        import time
        max_retries = 3
        
        for attempt in range(max_retries):
            try:
                logger.info(f"Sending question to Gemini: '{question}' (Attempt {attempt + 1})")
                # Resize image to 1024x1024 if present to speed up API response while maintaining accuracy
                if image:
                    image.thumbnail((1024, 1024), Image.Resampling.BILINEAR)
                
                prompt = f"{SYSTEM_PROMPT}\n\n"
                
                if active_app and not is_red_mode:
                    prompt += f"CRITICAL CONTEXT: The user is currently using the application: '{active_app}'. Please interpret the screenshot and answer their question specifically in the context of this software.\n\n"
                
                if is_red_mode:
                    prompt += "CRITICAL INSTRUCTION: You are in CAMERA MODE (Red Mode). The image provided is a photo taken from the user's physical webcam! Help them with whatever physical object they are showing you. If the user asks WHERE something is (e.g. 'Where is the spacebar?' or 'How do I turn this on?'), you MUST return `target_coordinates` in the format [ymin, xmin, ymax, xmax] scaled to 1000x1000 so we can draw a box over the object in the live camera feed! Set is_task_complete to true.\n\n"
                    
                if current_task:
                    prompt += f"Original Goal: {current_task}\n"
                if previous_instruction:
                    if isinstance(previous_instruction, list) and len(previous_instruction) > 0:
                        hist_str = "\n".join([f"{i+1}. {x}" for i, x in enumerate(previous_instruction)])
                        prompt += f"Task History (Steps taken so far):\n{hist_str}\n"
                        last_action = previous_instruction[-1]
                    else:
                        prompt += f"Previous Instruction: {previous_instruction}\n"
                        last_action = previous_instruction
                        
                    prompt += f"CRITICAL: First, verify if the user successfully completed the last instruction ('{last_action}') based on the current screenshot.\n"
                    prompt += "Look carefully for visual cues like highlighted selections, blue borders, new menus, or changed states that prove they did it.\n"
                    prompt += "- If they DID, act like an encouraging friend and praise them briefly. If the original goal is now fully achieved, set is_task_complete to true, target to null, and provide a 'Task Recap' in the spoken_explanation summarizing the steps they took. If more steps are needed, provide the NEXT single step.\n"
                    prompt += "- If they made a clear mistake (clicked the wrong thing, caused an error, or opened the wrong menu), offer Undo Assistance: say 'Oops! That wasn't quite right, but don't worry. Let's just click Undo (or press Ctrl+Z) right here and try again.' and guide them to undo it.\n"
                    prompt += "- If the screen appears to be loading (e.g. loading spinners, blank pages) OR if the screen hasn't changed at all yet because the page is slow to load, set is_loading to true, is_task_complete to false, and target to null.\n"
                    prompt += "- If they simply haven't done it yet (and it's not loading), warmly and patiently explain what they missed and ask them to try again. Keep it friendly and step-by-step. Do not advance until they get it right.\n"
                    
                if conversation_history:
                    prompt += "\n\nCRITICAL CONTEXT: Previous conversation in this session:\n"
                    for turn in conversation_history:
                        role_label = "User" if turn.get("role") == "user" else "Assistant"
                        prompt += f"{role_label}: {turn.get('content')}\n"
                    prompt += "\nPlease answer the user's latest question directly within the context of the conversation above. CRITICAL: Do NOT repeat previous answers or explanations from the session history. Address the new follow-up question directly, clearly, and without repetition.\n"

                if audio_bytes:
                    prompt += "\nCRITICAL: The user has provided an AUDIO clip of their voice instead of text. Please TRANSCRIBE what they said and put it in the `user_query` field in the JSON response, then answer their question based on the audio and the screenshot."
                else:
                    prompt += f"\nUser Question/Task: {question}"
                
                req_contents = [prompt]
                if image:
                    req_contents.append(image)
                if audio_bytes:
                    req_contents.append(types.Part.from_bytes(data=audio_bytes, mime_type="audio/wav"))
                
                response_stream = self.client.models.generate_content_stream(
                    model=self.model_name,
                    contents=req_contents,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        response_schema=AIResponseSchema,
                    )
                )
                
                full_text = ""
                last_spoken_len = 0
                import re
                
                from core.tts_service import smart_split_sentences
                for chunk in response_stream:
                    if chunk.text:
                        full_text += chunk.text
                        if stream_callback:
                            match = re.search(r'"spoken_explanation"\s*:\s*"((?:[^"\\]|\\.)*)', full_text)
                            if match:
                                current_spoken = match.group(1).replace('\\"', '"').replace('\\n', '\n')
                                sentences = smart_split_sentences(current_spoken)
                                if len(sentences) > 1:
                                    # Speak completed sentences without adding trailing spaces after periods
                                    complete_sentences = "".join(sentences[:-1])
                                    if len(complete_sentences) > last_spoken_len:
                                        new_text = complete_sentences[last_spoken_len:]
                                        if new_text.strip():
                                            stream_callback(re.sub(r'\.\s+', '.', new_text))
                                        last_spoken_len = len(complete_sentences)
                                    
                if stream_callback:
                    match = re.search(r'"spoken_explanation"\s*:\s*"((?:[^"\\]|\\.)*)', full_text)
                    if match:
                        current_spoken = match.group(1).replace('\\"', '"').replace('\\n', '\n')
                        if len(current_spoken) > last_spoken_len:
                            new_text = current_spoken[last_spoken_len:]
                            if new_text.strip():
                                stream_callback(re.sub(r'\.\s+', '.', new_text))
                
                return parse_ai_response(full_text)
            except Exception as e:
                error_str = str(e).lower()
                if attempt < max_retries - 1 and ("503" in error_str or "unavailable" in error_str or "429" in error_str or "resource_exhausted" in error_str or "11001" in error_str or "getaddrinfo" in error_str or "connection" in error_str or "timeout" in error_str):
                    wait_time = 2 ** attempt
                    logger.warning(f"API busy or unavailable. Retrying in {wait_time}s... Error: {error_str[:50]}")
                    time.sleep(wait_time)
                    continue
                    
                logger.error(f"Error calling Gemini API: {e}")
                
                friendly_error = "Sorry, I'm having trouble connecting to the AI right now."
                if "429" in error_str or "resource_exhausted" in error_str:
                    friendly_error = "Sorry, we've hit our AI usage limit for now. Please wait a little while and try again."
                elif "11001" in error_str or "connection" in error_str or "getaddrinfo" in error_str:
                    friendly_error = "Sorry, I can't connect to the internet. Please check your network connection."
                    
                return {
                "application": "Error",
                "page": "Error",
                "answer": f"Error: {str(e)[:20]}",
                "spoken_explanation": friendly_error,
                "target": None,
                "target_coordinates": [0, 0, 0, 0],
                "screen_region": "center",
                "is_task_complete": False,
                "is_error": True,
                "confidence": 0.0
            }
