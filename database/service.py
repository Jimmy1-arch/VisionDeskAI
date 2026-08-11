"""
database/service.py

A TinyDB wrapper that stores interaction history (questions, answers, timestamps) locally.
"""

import os
from sqlalchemy import create_engine, text, func, desc
from sqlalchemy.orm import sessionmaker
from sqlalchemy.exc import OperationalError
from database.models import Base, Interaction, InteractionType
from utils.logger import setup_logger
from datetime import datetime

logger = setup_logger("DatabaseService")

class DatabaseService:
    def __init__(self, db_url="mysql+pymysql://root@127.0.0.1:3306/visiondeskai"):
        self.db_url = db_url
        self.engine = None
        self.Session = None

    def initialize_db(self):
        try:
            # First connect without database to create it if it doesn't exist
            base_url = self.db_url.rsplit('/', 1)[0]
            temp_engine = create_engine(base_url)
            with temp_engine.connect() as conn:
                conn.execute(text("CREATE DATABASE IF NOT EXISTS visiondeskai"))
                conn.commit()
        except Exception as e:
            logger.error(f"Could not create database: {e}")
            
        try:
            self.engine = create_engine(self.db_url)
            Base.metadata.create_all(self.engine)
            self.Session = sessionmaker(bind=self.engine)
            logger.info("Database initialized successfully.")
        except Exception as e:
            logger.error(f"Failed to initialize database: {e}")
            self.engine = None
            self.Session = None

    def save_interaction(self, session_id: str, interaction_type: InteractionType, query_text: str, answer_text: str, image_path: str = None, response_time_ms: int = None):
        if not self.Session:
            logger.warning("Database not initialized, skipping save_interaction")
            return
            
        try:
            with self.Session() as session:
                interaction = Interaction(
                    session_id=session_id,
                    interaction_type=interaction_type,
                    query_text=query_text,
                    answer_text=answer_text,
                    image_path=image_path,
                    response_time_ms=response_time_ms
                )
                session.add(interaction)
                session.commit()
                logger.info("Saved interaction to database.")
        except Exception as e:
            logger.error(f"Failed to save interaction: {e}")

    def get_recent_sessions(self, limit: int = 20):
        if not self.Session:
            return []
            
        try:
            with self.Session() as session:
                # Get distinct session_ids ordered by latest timestamp
                sessions = session.query(
                    Interaction.session_id, 
                    func.max(Interaction.timestamp).label('last_active')
                ).group_by(Interaction.session_id).order_by(desc('last_active')).limit(limit).all()
                return [{"session_id": s.session_id, "last_active": s.last_active} for s in sessions]
        except Exception as e:
            logger.error(f"Failed to get recent sessions: {e}")
            return []

    def get_interactions_by_session(self, session_id: str):
        if not self.Session:
            return []
            
        try:
            with self.Session() as session:
                interactions = session.query(Interaction).filter_by(session_id=session_id).order_by(Interaction.timestamp).all()
                return [i.to_dict() for i in interactions]
        except Exception as e:
            logger.error(f"Failed to get interactions: {e}")
            return []

    def get_statistics(self):
        if not self.Session:
            return {"total": 0, "text": 0, "camera": 0}
        try:
            with self.Session() as session:
                total = session.query(Interaction).count()
                text_count = session.query(Interaction).filter(Interaction.interaction_type == InteractionType.TEXT).count()
                camera_count = session.query(Interaction).filter(Interaction.interaction_type == InteractionType.CAMERA).count()
                
                return {
                    "total": total,
                    "text": text_count,
                    "camera": camera_count
                }
        except Exception as e:
            logger.error(f"Failed to get statistics: {e}")
            return {"total": 0, "text": 0, "camera": 0}

    def get_all_interactions(self, limit: int = 100):
        if not self.Session:
            return []
        try:
            with self.Session() as session:
                interactions = session.query(Interaction).order_by(desc(Interaction.timestamp)).limit(limit).all()
                return [i.to_dict() for i in interactions]
        except Exception as e:
            logger.error(f"Failed to get all interactions: {e}")
            return []

    def get_average_response_time(self):
        if not self.Session:
            return 0
        try:
            with self.Session() as session:
                avg_time = session.query(func.avg(Interaction.response_time_ms)).scalar()
                return int(avg_time) if avg_time else 0
        except Exception as e:
            logger.error(f"Failed to get average response time: {e}")
            return 0
