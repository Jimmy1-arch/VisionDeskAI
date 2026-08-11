"""
utils/config.py

Utility for securely storing and retrieving configuration data (like API keys) using keyring.
"""

import os
from PySide6.QtCore import QSettings

class ConfigManager:
    """Manages application configuration securely using QSettings, falling back to os.getenv if missing."""
    
    ORGANIZATION_NAME = "VisionDesk"
    APPLICATION_NAME = "VisionDeskAI"
    
    @classmethod
    def get_settings(cls):
        return QSettings(cls.ORGANIZATION_NAME, cls.APPLICATION_NAME)

    @classmethod
    def get_api_key(cls, key_name: str) -> str:
        """Get the API key from QSettings or fallback to environment variables."""
        settings = cls.get_settings()
        val = settings.value(key_name, "")
        if val:
            return str(val)
        return os.getenv(key_name, "")
        
    @classmethod
    def set_api_key(cls, key_name: str, key_value: str):
        settings = cls.get_settings()
        settings.setValue(key_name, key_value)
        settings.sync()
        
    @classmethod
    def are_keys_set(cls) -> bool:
        """Check if both required API keys are configured."""
        gemini = cls.get_api_key("GEMINI_API_KEY")
        aai = cls.get_api_key("ASSEMBLYAI_API_KEY")
        return bool(gemini and aai)
