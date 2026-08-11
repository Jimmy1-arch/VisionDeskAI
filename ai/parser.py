"""
ai/parser.py

Parses the JSON response from the Gemini API and extracts actions, targets, and explanations.
"""

import json
from utils.logger import setup_logger

logger = setup_logger("Parser")

def parse_ai_response(response_text: str) -> dict:
    try:
        text = response_text.strip()
        if text.startswith("```json"):
            text = text[7:]
        if text.startswith("```"):
            text = text[3:]
        if text.endswith("```"):
            text = text[:-3]
        
        data = json.loads(text.strip())
        # Default to True for safety if model forgets
        if "is_task_complete" not in data:
            data["is_task_complete"] = True
        return data
    except json.JSONDecodeError as e:
        logger.error(f"Failed to parse JSON: {e} - Response: {response_text}")
        return {
            "application": "Unknown",
            "page": "Unknown",
            "answer": "I'm sorry, I couldn't understand the screen context.",
            "target": None,
            "target_coordinates": [0, 0, 0, 0],
            "screen_region": "center",
            "is_task_complete": True,
            "confidence": 0.0
        }
