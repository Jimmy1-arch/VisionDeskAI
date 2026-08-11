"""
core/state.py

Defines the AppState Enum representing the various states (IDLE, LISTENING, PROCESSING, ANSWERING, WAITING_USER_ACTION).
"""

from enum import Enum, auto

class AppState(Enum):
    IDLE = auto()          # Following cursor
    LISTENING = auto()     # Showing input box
    PROCESSING = auto()    # Taking screenshot and calling AI
    ANSWERING = auto()     # Showing overlay and bubble
    WAITING_USER_ACTION = auto()  # Waiting for user click to advance task
