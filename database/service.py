"""
database/service.py

A TinyDB wrapper that stores interaction history (questions, answers, timestamps) locally.
"""

import os
import sys
from sqlalchemy import create_engine, text, func, desc
from sqlalchemy.orm import sessionmaker
from sqlalchemy.exc import OperationalError
from database.models import Base, Interaction, InteractionType
from utils.logger import setup_logger
from datetime import datetime

logger = setup_logger("DatabaseService")

def _get_project_root():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

class DatabaseService:
    def __init__(self, db_url=None):
        if db_url is None:
            data_dir = os.path.join(_get_project_root(), "data")
            os.makedirs(data_dir, exist_ok=True)
            db_path = os.path.join(data_dir, "interactions.db").replace('\\', '/')
            self.db_url = f"sqlite:///{db_path}"
        else:
            self.db_url = db_url
        self.engine = None
        self.Session = None

    def initialize_db(self):
        if self.db_url.startswith("mysql"):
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
            
            # Safe Migration for new columns
            with self.engine.connect() as conn:
                try:
                    conn.execute(text("ALTER TABLE interactions ADD COLUMN mode VARCHAR(50) DEFAULT 'cloud'"))
                    conn.commit()
                except Exception:
                    pass
                try:
                    conn.execute(text("ALTER TABLE interactions ADD COLUMN model_name VARCHAR(100) DEFAULT 'gemini'"))
                    conn.commit()
                except Exception:
                    pass
                    
            logger.info("Database initialized successfully.")
        except Exception as e:
            logger.error(f"Failed to initialize database: {e}")
            self.engine = None
            self.Session = None

    def save_interaction(self, session_id: str, interaction_type: InteractionType, query_text: str, answer_text: str, image_path: str = None, response_time_ms: int = None, mode: str = "cloud", model_name: str = "gemini"):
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
                    response_time_ms=response_time_ms,
                    mode=mode,
                    model_name=model_name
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

    def _remove_image_file(self, image_path: str):
        if not image_path:
            return
        try:
            full_path = image_path if os.path.isabs(image_path) else os.path.abspath(image_path)
            if os.path.exists(full_path):
                os.remove(full_path)
        except Exception as e:
            logger.warning(f"Failed to remove image file '{image_path}': {e}")

    def delete_session(self, session_id: str, delete_images: bool = True) -> tuple[bool, int]:
        """
        Permanently delete all interactions belonging to a specific session_id.
        Optionally deletes referenced image files from disk.
        Returns (success: bool, deleted_count: int).
        """
        if not self.Session:
            logger.warning("Database not initialized, skipping delete_session")
            return False, 0

        try:
            with self.Session() as session:
                interactions = session.query(Interaction).filter_by(session_id=session_id).all()
                count = len(interactions)
                if count == 0:
                    return True, 0

                image_paths = [ix.image_path for ix in interactions if ix.image_path]
                session.query(Interaction).filter_by(session_id=session_id).delete(synchronize_session=False)
                session.commit()

            if delete_images:
                for img_p in image_paths:
                    self._remove_image_file(img_p)

            logger.info(f"Successfully deleted session '{session_id}' ({count} interactions).")
            return True, count
        except Exception as e:
            logger.error(f"Failed to delete session '{session_id}': {e}")
            return False, 0

    def delete_sessions_by_date(self, date_str: str, delete_images: bool = True) -> tuple[bool, int]:
        """
        Permanently delete all interactions recorded on a specific date (YYYY-MM-DD).
        Optionally deletes referenced image files from disk.
        Returns (success: bool, deleted_count: int).
        """
        if not self.Session:
            logger.warning("Database not initialized, skipping delete_sessions_by_date")
            return False, 0

        try:
            start_dt = datetime.strptime(date_str, "%Y-%m-%d")
            end_dt = start_dt.replace(hour=23, minute=59, second=59, microsecond=999999)

            with self.Session() as session:
                interactions = session.query(Interaction).filter(
                    Interaction.timestamp >= start_dt,
                    Interaction.timestamp <= end_dt
                ).all()
                count = len(interactions)
                if count == 0:
                    return True, 0

                image_paths = [ix.image_path for ix in interactions if ix.image_path]
                session.query(Interaction).filter(
                    Interaction.timestamp >= start_dt,
                    Interaction.timestamp <= end_dt
                ).delete(synchronize_session=False)
                session.commit()

            if delete_images:
                for img_p in image_paths:
                    self._remove_image_file(img_p)

            logger.info(f"Successfully deleted {count} interactions for date {date_str}.")
            return True, count
        except Exception as e:
            logger.error(f"Failed to delete interactions for date '{date_str}': {e}")
            return False, 0

    def delete_all_history(self, delete_images: bool = True) -> tuple[bool, int]:
        """
        Permanently delete all interaction records entirely from the database.
        Optionally deletes referenced image files from disk and cleans up orphaned captures.
        Returns (success: bool, deleted_count: int).
        """
        if not self.Session:
            logger.warning("Database not initialized, skipping delete_all_history")
            return False, 0

        try:
            with self.Session() as session:
                interactions = session.query(Interaction).all()
                count = len(interactions)
                image_paths = [ix.image_path for ix in interactions if ix.image_path]

                session.query(Interaction).delete(synchronize_session=False)
                session.commit()

            # Vacuum SQLite database to reclaim disk space
            if self.engine and "sqlite" in self.db_url:
                try:
                    with self.engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
                        conn.execute(text("VACUUM"))
                except Exception as e:
                    logger.warning(f"Failed to vacuum sqlite db: {e}")

            if delete_images:
                for img_p in image_paths:
                    self._remove_image_file(img_p)

                # Also clean up any orphaned capture images in data/images
                data_images_dir = os.path.join(_get_project_root(), "data", "images")
                if os.path.exists(data_images_dir):
                    for fname in os.listdir(data_images_dir):
                        if fname.startswith("img_") and fname.endswith(".png"):
                            try:
                                os.remove(os.path.join(data_images_dir, fname))
                            except Exception:
                                pass

            logger.info(f"Successfully deleted all {count} interactions entirely from database.")
            return True, count
        except Exception as e:
            logger.error(f"Failed to delete all history: {e}")
            return False, 0

