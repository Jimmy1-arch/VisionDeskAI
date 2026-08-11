"""
ai/gemini_client.py

Client wrapper for communicating with the Google Gemini API.
Handles resizing images, constructing multi-modal prompts, and sending requests.
"""
import os
from PIL import Image
from google import genai
from ai.prompts import SYSTEM_PROMPT
from ai.parser import parse_ai_response
from utils.config import ConfigManager
from utils.logger import setup_logger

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
        self.model_name = "gemini-3.1-flash-lite"

    def ask_screen_question(self, image: Image.Image, question: str, current_task: str = None, previous_instruction = None, is_red_mode: bool = False, active_app: str = None) -> dict:
        """
        Takes a screenshot (or webcam frame) and a user question, constructs a specialized
        prompt depending on the current mode and history, and fetches a response.
        Returns a dictionary containing the parsed JSON response.
        """
        try:
            logger.info(f"Sending question to Gemini: '{question}'")
            # Resize image to 1024x1024 to speed up API response while maintaining accuracy
            image.thumbnail((1024, 1024), Image.Resampling.BILINEAR)
            logger.info(f"Resized image for AI to {image.size}")
            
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
                prompt += "- If they simply haven't done it yet, warmly and patiently explain what they missed and ask them to try again. Keep it friendly and step-by-step. Do not advance until they get it right.\n"
                
            prompt += f"\nUser Question/Task: {question}"
            
            response = self.client.models.generate_content(
                model=self.model_name,
                contents=[prompt, image],
            )
            
            return parse_ai_response(response.text)
        except Exception as e:
            logger.error(f"Error calling Gemini API: {e}")
            return {
                "application": "Error",
                "page": "Error",
                "answer": f"Error: {str(e)[:20]}",
                "spoken_explanation": f"Sorry, there was an error connecting to AI: {str(e)}",
                "target": None,
                "target_coordinates": [0, 0, 0, 0],
                "screen_region": "center",
                "is_task_complete": True,
                "confidence": 0.0
            }
