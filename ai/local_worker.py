"""
ai/local_worker.py

QThread worker for Local Mode. Downscales screenshots and processes AI requests using Ollama.
"""

import io
import json
import re
from PIL import Image
from PySide6.QtCore import QThread, Signal
from utils.logger import setup_logger
from ai.ollama_client import LocalAIClient

logger = setup_logger("LocalAIWorker")

class LocalAIWorker(QThread):
    finished = Signal(dict)
    text_stream = Signal(str)
    ui_stream = Signal(str)
    
    def __init__(self, client: LocalAIClient, image: Image.Image, question: str, image_path=None, audio_bytes=None, current_task=None, previous_instruction=None, is_detailed_mode=False, active_app=None, is_selection_query=False, is_pasted_image=False, conversation_history=None, parent=None):
        super().__init__(parent)
        self.client = client
        self.image = image
        self.question = question
        self.image_path = image_path
        self.audio_bytes = audio_bytes
        self.is_detailed_mode = is_detailed_mode
        self.is_selection_query = is_selection_query
        self.is_pasted_image = is_pasted_image
        self.conversation_history = conversation_history or []
        
    def run(self):
        # 0. Save image in background if path provided
        if self.image and self.image_path:
            import threading
            import os
            img_copy = self.image.copy()
            def save_img():
                try:
                    os.makedirs(os.path.dirname(self.image_path), exist_ok=True)
                    img_copy.save(self.image_path)
                except Exception as e:
                    logger.error(f"Failed to save image in background: {e}")
            threading.Thread(target=save_img, daemon=True).start()

        # 1.5 Check for clipboard intent
        import re
        self.should_copy_to_clipboard = bool(re.search(r'\bclipboard[a-z]*\b', self.question, re.IGNORECASE))
        
        # 1. Check availability
        is_avail, err_msg = self.client.check_availability()
        if not is_avail:
            self.finished.emit({
                "answer": err_msg,
                "is_error": True,
                "spoken_explanation": err_msg,
                "is_task_complete": True
            })
            return
            
        # 2. Downscale image if vision is needed
        image_bytes = None
        scale_x = 1.0
        scale_y = 1.0
        
        if self.image and (self.client.should_use_vision(self.question) or self.is_selection_query or self.is_pasted_image):
            if self.is_selection_query:
                # Selection crops are already scaled optimally by capture/selection.py
                resized = self.image
            else:
                orig_w, orig_h = self.image.size
                max_size = 1024
                
                if orig_w > max_size or orig_h > max_size:
                    if orig_w > orig_h:
                        new_w = max_size
                        new_h = int((max_size / orig_w) * orig_h)
                    else:
                        new_h = max_size
                        new_w = int((max_size / orig_h) * orig_w)
                    
                    scale_x = orig_w / new_w
                    scale_y = orig_h / new_h
                    
                    resized = self.image.resize((new_w, new_h), Image.LANCZOS)
                else:
                    resized = self.image
                
            if resized.mode != "RGB":
                resized = resized.convert("RGB")

            img_byte_arr = io.BytesIO()
            resized.save(img_byte_arr, format='JPEG', quality=85 if (self.is_selection_query or self.is_pasted_image) else 80)
            image_bytes = img_byte_arr.getvalue()
            
            if self.is_pasted_image:
                logger.info(f"Using pasted image of size {resized.size[0]}x{resized.size[1]} for Local Mode")
            elif not self.is_selection_query:
                logger.info(f"Downscaled image from {orig_w}x{orig_h} to {resized.size[0]}x{resized.size[1]} for Local Mode")
            else:
                logger.info(f"Using selection crop of size {resized.size[0]}x{resized.size[1]}")

        # 3. Call Ollama Client
        result = self.client.ask(
            prompt=self.question,
            image_bytes=image_bytes,
            stream_callback=self.text_stream.emit,
            ui_stream_callback=self.ui_stream.emit,
            is_detailed_mode=self.is_detailed_mode,
            is_selection_query=self.is_selection_query,
            is_pasted_image=self.is_pasted_image,
            conversation_history=self.conversation_history
        )
        
        # 4. Extract coordinates if any
        answer = result.get("answer", "")
        # Look for [ymin, xmin, ymax, xmax] at the end or anywhere in text
        coords_match = re.search(r'\[(\d+),\s*(\d+),\s*(\d+),\s*(\d+)\]', answer)
        target_coords = [0, 0, 0, 0]
        
        if coords_match and not self.is_pasted_image:
            try:
                ymin, xmin, ymax, xmax = map(int, coords_match.groups())
                # Scale up to original capture size
                orig_ymin = int(ymin * scale_y)
                orig_xmin = int(xmin * scale_x)
                orig_ymax = int(ymax * scale_y)
                orig_xmax = int(xmax * scale_x)
                
                # Convert to normalized 0-1000 scale that the rest of the app uses
                if self.image:
                    orig_w, orig_h = self.image.size
                    norm_ymin = int((orig_ymin / orig_h) * 1000)
                    norm_xmin = int((orig_xmin / orig_w) * 1000)
                    norm_ymax = int((orig_ymax / orig_h) * 1000)
                    norm_xmax = int((orig_xmax / orig_w) * 1000)
                    target_coords = [norm_ymin, norm_xmin, norm_ymax, norm_xmax]
                    logger.info(f"Local AI pointed to absolute coords {[ymin, xmin, ymax, xmax]}, scaled to {[orig_ymin, orig_xmin, orig_ymax, orig_xmax]}, normalized to {target_coords}")
                
                # Clean up the output text by removing the coordinates so TTS doesn't speak them
                answer = answer.replace(coords_match.group(0), "").strip()
                result["answer"] = answer
                
            except Exception as e:
                logger.error(f"Failed to parse coordinates: {e}")
        elif coords_match and self.is_pasted_image:
            # Clean up coordinates in case local model still output them
            answer = answer.replace(coords_match.group(0), "").strip()
            result["answer"] = answer
                
        if getattr(self, 'should_copy_to_clipboard', False):
            try:
                from ai.clipboard_format import format_for_clipboard
                formatted = format_for_clipboard(self.question, result["answer"])
                result["copied_text"] = formatted
                result["show_clipboard_toast"] = True
            except Exception as e:
                logger.error(f"Clipboard formatting failed: {e}")
                
        result["target_coordinates"] = target_coords
        
        # Fetch youtube suggestions
        try:
            import urllib.request
            import urllib.parse
            import base64
            
            query_encoded = urllib.parse.quote(self.question)
            req = urllib.request.Request('https://www.youtube.com/results?search_query=' + query_encoded, headers={'User-Agent': 'Mozilla/5.0'})
            html = urllib.request.urlopen(req, timeout=3).read().decode()
            
            match = re.search(r'ytInitialData = ({.*?});</script>', html)
            if match:
                data = json.loads(match.group(1))
                contents = data['contents']['twoColumnSearchResultsRenderer']['primaryContents']['sectionListRenderer']['contents'][0]['itemSectionRenderer']['contents']
                
                vid_count = 0
                yt_html = "<br><br><b style='color: #FF5555;'>Suggested Videos:</b><br>"
                for item in contents:
                    if 'videoRenderer' in item:
                        vid = item['videoRenderer']['videoId']
                        title = item['videoRenderer']['title']['runs'][0]['text']
                        
                        # Download thumbnail and convert to base64
                        try:
                            thumb_req = urllib.request.Request(f'https://img.youtube.com/vi/{vid}/mqdefault.jpg', headers={'User-Agent': 'Mozilla/5.0'})
                            img_data = urllib.request.urlopen(thumb_req, timeout=2).read()
                            b64_img = base64.b64encode(img_data).decode('utf-8')
                            img_tag = f'<img src="data:image/jpeg;base64,{b64_img}" width="160" height="90"><br>'
                        except Exception as e:
                            logger.error(f"Failed to fetch thumbnail for {vid}: {e}")
                            img_tag = ""
                            
                        yt_html += f'<br><a href="https://www.youtube.com/watch?v={vid}">{img_tag}</a><a href="https://www.youtube.com/watch?v={vid}" style="color: #66B2FF; text-decoration: none;">{title}</a><br>'
                        vid_count += 1
                        if vid_count >= 2:
                            break
                            
                if vid_count > 0:
                    result["answer"] = result["answer"] + "[[YT_SUGGESTIONS_HTML]]" + yt_html
        except Exception as e:
            logger.error(f"Failed to fetch YouTube suggestions: {e}")

        self.finished.emit(result)
