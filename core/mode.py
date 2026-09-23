"""
core/mode.py

Defines the AppMode Enum representing whether the app is using CLOUD (Gemini) or LOCAL (Ollama) processing.
"""

from enum import Enum, auto

class AppMode(Enum):
    CLOUD = auto()
    LOCAL = auto()
