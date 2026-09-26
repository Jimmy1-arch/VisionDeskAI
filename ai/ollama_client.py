"""
ai/ollama_client.py

Handles interaction with the local Ollama instance (qwen2.5vl:3b).
Supports vision and text queries.
"""

import os
import json
import base64
import ollama
from ollama import Client
from utils.logger import setup_logger
from utils.config import ConfigManager

logger = setup_logger("OllamaClient")

class LocalAIClient:
    def __init__(self):
        host = os.environ.get("OLLAMA_HOST", "http://localhost:11434")
        self.model = os.environ.get("OLLAMA_MODEL", "qwen2.5vl:3b")
        self.client = Client(host=host)
        self.is_warmed_up = False
        
    def check_availability(self):
        """Check if Ollama is running and model is pulled."""
        try:
            models = self.client.list()
            model_names = [m['name'] if isinstance(m, dict) else getattr(m, 'model', getattr(m, 'name', str(m))) for m in getattr(models, 'models', [])]
            if not any(self.model in name for name in model_names):
                return False, f"Model {self.model} not found. Please run: ollama pull {self.model}"
            return True, ""
        except Exception as e:
            logger.error(f"Ollama connection error: {e}")
            return False, "Ollama isn't running. Start Ollama and try again."

    def warmup(self):
        if self.is_warmed_up:
            return
        logger.info(f"Warming up local model {self.model}...")
        try:
            # Send a tiny request to load the model into memory with a 30m keep_alive
            self.client.generate(model=self.model, prompt="hi", keep_alive="30m")
            self.is_warmed_up = True
            logger.info("Local model warmed up.")
        except Exception as e:
            logger.error(f"Warmup failed: {e}")

    def should_use_vision(self, question: str) -> bool:
        """Heuristic to determine if a question requires screen vision."""
        if not question:
            return False
            
        q_lower = question.lower()
        if q_lower.startswith("screen:"):
            return True
            
        vision_keywords = ["screen", "this", "here", "where is", "what's on", "what is on", "error", "summarize"]
        return any(kw in q_lower for kw in vision_keywords)

    def ask(self, prompt: str, image_bytes: bytes = None, stream_callback=None, ui_stream_callback=None, is_detailed_mode: bool = False, is_selection_query: bool = False) -> dict:
        """
        Query Ollama. If image_bytes is provided and heuristic passes, send vision request.
        Otherwise, text-only request for lower latency.
        """
        use_vision = True if (image_bytes and (is_detailed_mode or is_selection_query)) else (self.should_use_vision(prompt) if image_bytes else False)
        
        from ai.prompts import LOCAL_SELECTION_SYSTEM_PROMPT
        
        if is_selection_query:
            system_prompt = LOCAL_SELECTION_SYSTEM_PROMPT
        else:
            system_prompt = (
                "You are a helpful, precise, and friendly desktop assistant. "
                "Explain your answers in detail, like a knowledgeable friend breaking things down clearly. "
                "You must NOT use markdown formatting symbols (no *, **, #, -, _, backticks). "
                "Never mention or describe your formatting choices (no 'I'll bold this'). "
                "Write math using plain, natural language or readable Unicode (e.g., 'square root of 16' or '√16' instead of 'sqrt(16)', '5 squared' or '5²' instead of '5^2' or '5**2', '3 times 4' or '3 × 4' instead of '3*4', '1 divided by 2' or '1 ÷ 2' instead of '1/2', 'pi' or 'π' instead of 'PI'). "
                "Your answer will be read aloud by TTS and shown in a plain text bubble, so it must read completely naturally."
            )
            
            if use_vision:
                system_prompt += (
                    "You can see the user's screen. If the user asks where something is, respond with its exact absolute pixel coordinates "
                    "in the format [ymin, xmin, ymax, xmax] at the end of your response. Never invent UI that isn't visible. "
                    "Say so if you cannot see something."
                )
            else:
                system_prompt += (
                    "You are answering a general question. You do not have access to the screen for this query."
                )
                
        # Fast TTFT for selection queries
        num_predict = 1024
        if is_selection_query:
            num_predict = 150

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": prompt}
        ]
        
        if use_vision and image_bytes:
            b64_img = base64.b64encode(image_bytes).decode('utf-8')
            messages[1]["images"] = [b64_img]

        logger.info(f"Sending request to Ollama (Vision: {use_vision})...")
        try:
            response = self.client.chat(
                model=self.model,
                messages=messages,
                stream=True,
                keep_alive="30m",
                options={
                    "temperature": 0.4,
                    "num_ctx": 4096,
                    "num_predict": num_predict
                }
            )

            full_text = ""
            last_spoken_len = 0
            import re
            
            from ai.response_cleaner import clean_response
            
            for chunk in response:
                content = chunk['message']['content']
                if content:
                    full_text += content
                    
                    if ui_stream_callback:
                        ui_stream_callback(clean_response(full_text.strip()))
                        
                    if stream_callback:
                        sentences = re.split(r'([.!?\n]+)', full_text)
                        complete_sentences = ""
                        for i in range(0, len(sentences) - 1, 2):
                            complete_sentences += sentences[i] + sentences[i+1]
                            
                        if len(complete_sentences) > last_spoken_len:
                            new_text = complete_sentences[last_spoken_len:]
                            # Strip out coordinate markers if they are partially matching so TTS doesn't speak them
                            # It's tricky to strip partial coordinates, but at least we don't speak word-by-word
                            if new_text.strip():
                                stream_callback(clean_response(new_text))
                            last_spoken_len = len(complete_sentences)
                            
            if stream_callback and len(full_text) > last_spoken_len:
                new_text = full_text[last_spoken_len:]
                if new_text.strip():
                    stream_callback(clean_response(new_text))
                        
            return {"answer": clean_response(full_text.strip()), "is_error": False, "is_task_complete": True}
            
        except Exception as e:
            logger.error(f"Ollama chat error: {e}")
            return {"answer": f"Error: {e}", "is_error": True, "spoken_explanation": "I encountered an error connecting to the local model."}
