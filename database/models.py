"""
database/models.py

Defines the data models (e.g. InteractionType) used when saving history to the database.
"""

from sqlalchemy import Column, Integer, String, DateTime, Text, Enum
from sqlalchemy.orm import declarative_base
from datetime import datetime
import enum

Base = declarative_base()

class InteractionType(enum.Enum):
    TEXT = "text"
    VOICE = "voice"
    CAMERA = "camera"

class Interaction(Base):
    __tablename__ = 'interactions'

    id = Column(Integer, primary_key=True, autoincrement=True)
    session_id = Column(String(100), nullable=False, index=True)
    timestamp = Column(DateTime, default=datetime.utcnow, index=True)
    interaction_type = Column(Enum(InteractionType), nullable=False)
    query_text = Column(Text, nullable=False)
    image_path = Column(String(500), nullable=True)  # Path to local image if any
    answer_text = Column(Text, nullable=False)
    response_time_ms = Column(Integer, nullable=True)
    mode = Column(String(50), nullable=True, default="cloud")
    model_name = Column(String(100), nullable=True, default="gemini")

    def to_dict(self):
        return {
            "id": self.id,
            "session_id": self.session_id,
            "timestamp": self.timestamp.isoformat(),
            "interaction_type": self.interaction_type.value,
            "query_text": self.query_text,
            "image_path": self.image_path,
            "answer_text": self.answer_text,
            "response_time_ms": self.response_time_ms,
            "mode": self.mode,
            "model_name": self.model_name
        }
