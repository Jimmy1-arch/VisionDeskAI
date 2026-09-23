import os
import sys
import pytest
from unittest.mock import MagicMock
from PIL import Image

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from ai.ollama_client import LocalAIClient
from ai.local_worker import LocalAIWorker
from core.mode import AppMode

def test_heuristic_routing():
    client = LocalAIClient()
    
    assert client.should_use_vision("What's on my screen?") == True
    assert client.should_use_vision("where is the start button") == True
    assert client.should_use_vision("summarize this page") == True
    assert client.should_use_vision("screen: What is the capital of France?") == True
    
    assert client.should_use_vision("What is the capital of France?") == False
    assert client.should_use_vision("Write a python script") == False
    assert client.should_use_vision("") == False

def test_coordinate_transformation():
    client = MagicMock()
    # Mock ask to return fake qwen absolute coordinates
    client.ask.return_value = {"answer": "The button is at [100, 200, 150, 300]."}
    client.should_use_vision.return_value = True
    client.check_availability.return_value = (True, "")
    
    # Original image is 2048x1024.
    # The downscaler will scale it to max 1024 on longest side -> 1024x512.
    # Scale_x = 2048/1024 = 2.0, Scale_y = 1024/512 = 2.0
    img = Image.new('RGB', (2048, 1024), color='white')
    
    worker = LocalAIWorker(client, img, "where is the button")
    
    # We will intercept the finished signal
    result = {}
    def on_finished(res):
        nonlocal result
        result = res
        
    worker.finished.connect(on_finished)
    worker.run()
    
    # ymin=100, xmin=200, ymax=150, xmax=300
    # Scaled back to original: ymin=200, xmin=400, ymax=300, xmax=600
    # Normalized (0-1000): 
    # ymin_norm = 200/1024 * 1000 = 195
    # xmin_norm = 400/2048 * 1000 = 195
    # ymax_norm = 300/1024 * 1000 = 292
    # xmax_norm = 600/2048 * 1000 = 292
    
    coords = result.get("target_coordinates")
    assert coords is not None
    assert coords == [195, 195, 292, 292]
    
    # Also check that the coordinates are removed from text
    assert result.get("answer") == "The button is at ."

def test_parser_fallback():
    client = MagicMock()
    # Mock ask to return NO coordinates
    client.ask.return_value = {"answer": "I don't see it."}
    client.should_use_vision.return_value = True
    client.check_availability.return_value = (True, "")
    
    img = Image.new('RGB', (800, 600), color='white')
    worker = LocalAIWorker(client, img, "where is the button")
    
    result = {}
    def on_finished(res):
        nonlocal result
        result = res
        
    worker.finished.connect(on_finished)
    worker.run()
    
    coords = result.get("target_coordinates")
    assert coords == [0, 0, 0, 0]
    assert result.get("answer") == "I don't see it."
