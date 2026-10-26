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
        self.coder_model = os.environ.get("OLLAMA_CODER_MODEL", "qwen2.5-coder:3b")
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

    def ask(self, prompt: str, image_bytes: bytes = None, stream_callback=None, ui_stream_callback=None, is_detailed_mode: bool = False, is_selection_query: bool = False, is_pasted_image: bool = False, conversation_history: list = None) -> dict:
        """
        Query Ollama. If image_bytes is provided and heuristic passes, send vision request.
        Otherwise, text-only request for lower latency.
        """
        use_vision = True if (image_bytes and (is_detailed_mode or is_selection_query or is_pasted_image)) else (self.should_use_vision(prompt) if image_bytes else False)
        
        from ai.prompts import LOCAL_SELECTION_SYSTEM_PROMPT
        
        if is_selection_query:
            system_prompt = LOCAL_SELECTION_SYSTEM_PROMPT
        else:
            system_prompt = (
                "You are a helpful, precise, and friendly desktop assistant. "
                "Provide clear, accurate, and direct answers aligned specifically with what the user is asking. "
                "Structure your response with separate paragraphs (separated by blank lines) for distinct concepts or thoughts. "
                "Use bullet points (• or -) or numbered points (1., 2.) when explaining multiple steps or listing items. "
                "Highlight key concepts, terms, and titles using **bold**. "
                "If the user asks for a simple explanation (e.g. for a child, 5-year-old, or beginner), explain simply using vivid everyday analogies without repeating yourself. "
                "CRITICAL ANTI-REPETITION RULES: "
                "Never repeat sentences, phrases, or analogies multiple times. "
                "Do not produce repetitive filler or meta-commentary. Just provide the direct answer. "
                "For follow-up questions, directly address what the user is asking in the context of previous conversation. Do NOT re-explain or regurgitate previous answers. "
                "CRITICAL FORMATTING: NEVER use backslashes or raw LaTeX math syntax (do NOT use \\(, \\), \\[, \\], \\text, \\frac, \\sqrt, \\,). Write math, formulas, and units using plain, natural language or readable Unicode (e.g., '9.8 m/s²' or '9.8 meters per second squared', 'square root of 16' or '√16', '5 squared' or '5²', '3 times 4' or '3 × 4', '1 divided by 2' or '1 ÷ 2', 'pi' or 'π'). "
                "Your answer will be read aloud by TTS and shown in a formatted text bubble, so it must read completely naturally without any backslashes."
            )
            
            if is_pasted_image:
                system_prompt += (
                    " You can see the image provided by the user. Carefully inspect the image and answer the user's question about it."
                )
            elif use_vision:
                system_prompt += (
                    " You can see the user's screen. If the user asks where something is, respond with its exact absolute pixel coordinates "
                    "in the format [ymin, xmin, ymax, xmax] at the end of your response. Never invent UI that isn't visible. "
                    "Say so if you cannot see something."
                )
            else:
                system_prompt += (
                    " You are answering a general question. You do not have access to the screen for this query."
                )
                
        # Generous token limit for complete explanations
        num_predict = 1024
        if is_selection_query:
            num_predict = 512

        from ai.response_cleaner import clean_response

        messages = [
            {"role": "system", "content": system_prompt}
        ]
        
        if conversation_history:
            for turn in conversation_history:
                raw_content = turn.get("content", "")
                cleaned_content = clean_response(raw_content) if raw_content else ""
                if cleaned_content:
                    messages.append({
                        "role": turn.get("role", "user"),
                        "content": cleaned_content
                    })

        user_prompt = prompt
        if is_selection_query:
            prefix = "Focus ONLY on the area enclosed inside the drawn red loop (ignore everything outside the loop):\n"
            if not user_prompt.startswith(prefix):
                user_prompt = f"{prefix}{user_prompt}"

        messages.append({"role": "user", "content": user_prompt})
        
        if use_vision and image_bytes:
            b64_img = base64.b64encode(image_bytes).decode('utf-8')
            messages[-1]["images"] = [b64_img]

        model_to_use = self.model
        if not use_vision and getattr(self, "coder_model", None):
            code_keywords = ["code", "bug", "error", "traceback", "syntax", "function", "fix this", "debug", "python", "javascript", "typescript", "cpp", "c++", "java"]
            if any(kw in prompt.lower() for kw in code_keywords):
                model_to_use = self.coder_model

        logger.info(f"Sending request to Ollama using model '{model_to_use}' (Vision: {use_vision})...")
        try:
            response = self.client.chat(
                model=model_to_use,
                messages=messages,
                stream=True,
                keep_alive="30m",
                options={
                    "temperature": 0.7,
                    "top_p": 0.9,
                    "repeat_penalty": 1.1,
                    "num_ctx": 4096,
                    "num_predict": num_predict,
                    "stop": ["<|im_end|>", "<|endoftext|>"]
                }
            )

            full_text = ""
            spoken_char_len = 0
            import re
            
            def extract_stream_chunks(text: str, offset: int, is_final: bool = False) -> tuple[list[str], int]:
                unspoken = text[offset:]
                if not unspoken:
                    return [], offset
                chunks = []
                cur = offset
                pattern = re.compile(r'^(.*?(?<!\b\d)(?<!\b[A-Z][a-z]))([.!?\n]+|:\s+)(\s+|$)', re.DOTALL)
                
                while unspoken:
                    accumulated = ""
                    adv = 0
                    rem = unspoken
                    while rem:
                        m = pattern.search(rem)
                        if m:
                            matched = m.group(0)
                            accumulated += matched
                            adv += len(matched)
                            rem = unspoken[adv:]
                            word_count = len(accumulated.strip().split())
                            min_words = 6 if offset == 0 else 8
                            if word_count >= min_words:
                                break
                        else:
                            break
                    
                    min_words = 6 if offset == 0 else 8
                    if accumulated and (len(accumulated.strip().split()) >= min_words or is_final):
                        chunks.append(accumulated)
                        cur += adv
                        unspoken = text[cur:]
                    elif is_final and unspoken.strip():
                        chunks.append(unspoken)
                        cur += len(unspoken)
                        unspoken = ""
                    else:
                        break
                        
                return chunks, cur

            for chunk in response:
                content = chunk['message']['content'] if isinstance(chunk, dict) else getattr(getattr(chunk, 'message', None), 'content', '')
                if content:
                    full_text += content
                    
                    # Real-time repetition loop detection using smart sentence splitting
                    from core.tts_service import smart_split_sentences
                    completed_sentences_list = smart_split_sentences(full_text)
                            
                    is_loop = False
                    if len(completed_sentences_list) >= 2:
                        latest_s = completed_sentences_list[-1]
                        latest_norm = re.sub(r'[^\w\s]', '', latest_s).lower()
                        if len(latest_norm) > 12:
                            prev_norms = [re.sub(r'[^\w\s]', '', x).lower() for x in completed_sentences_list[:-1]]
                            if latest_norm in prev_norms:
                                logger.warning(f"Repetition loop detected in stream: '{latest_s[:50]}...'. Terminating generation.")
                                cut_pos = full_text.rfind(latest_s)
                                if cut_pos > 0:
                                    full_text = full_text[:cut_pos].strip()
                                is_loop = True
                                
                    if not is_loop and len(full_text) > 150:
                        tail = full_text[-250:]
                        phrase_match = re.search(r'(\b(?:\w+\s+){3,}\w+)(?:\s+\1)', tail, re.IGNORECASE)
                        if phrase_match:
                            logger.warning("Repetition phrase loop detected in stream tail. Terminating generation.")
                            is_loop = True
                            
                    cleaned_current = clean_response(full_text.strip())
                    if ui_stream_callback:
                        ui_stream_callback(cleaned_current)
                        
                    if stream_callback:
                        new_chunks, spoken_char_len = extract_stream_chunks(full_text, spoken_char_len, is_final=False)
                        for c in new_chunks:
                            clean_c = clean_response(c).strip()
                            if clean_c:
                                stream_callback(clean_c)
                            
                    if is_loop:
                        break
                            
            if stream_callback:
                new_chunks, spoken_char_len = extract_stream_chunks(full_text, spoken_char_len, is_final=True)
                for c in new_chunks:
                    clean_c = clean_response(c).strip()
                    if clean_c:
                        stream_callback(clean_c)
                        
            return {"answer": clean_response(full_text.strip()), "is_error": False, "is_task_complete": True}
            
        except Exception as e:
            logger.error(f"Ollama chat error: {e}")
            # If Ollama aborted due to token repeat or engine cutoff, but we already have a generated answer,
            # salvage and display the valid answer rather than crashing with an error message
            if full_text and len(full_text.strip()) > 30:
                logger.info(f"Salvaged partial response ({len(full_text)} chars) despite Ollama abort: {e}")
                return {"answer": clean_response(full_text.strip()), "is_error": False, "is_task_complete": True}
            return {"answer": f"Error: {e}", "is_error": True, "spoken_explanation": "I encountered an error connecting to the local model."}
