import pytest
import re
from ai.clipboard_format import format_for_clipboard

def test_clipboard_detection():
    # Test the regex used in local_worker.py
    pattern = re.compile(r'\bclipboard[a-z]*\b', re.IGNORECASE)
    
    assert pattern.search("put this in my clipboard")
    assert pattern.search("Clipboard")
    assert pattern.search("copy to CLIPBOARD now")
    assert pattern.search("clipboard.")
    
    # Should match these as per requirements
    assert pattern.search("clipboards")
    assert pattern.search("clipboarded")
    
    # False positives to avoid:
    assert not pattern.search("noclipboard")

def test_format_short_answer():
    question = "What is 2+2?"
    answer = "The answer is 4."
    
    result = format_for_clipboard(question, answer)
    assert "Question: What is 2+2?" in result
    assert "Answer:\nThe answer is 4." in result

def test_format_list_answer():
    question = "How to make tea?"
    answer = "Here are the steps: 1. Boil water. 2. Put tea in cup. 3. Pour water."
    
    result = format_for_clipboard(question, answer)
    assert "Question: How to make tea?" in result
    assert "Answer:\nHere are the steps:\n1. Boil water.\n2. Put tea in cup.\n3. Pour water." in result

def test_format_strips_coordinates():
    question = "Where is the start button?"
    answer = "It is in the bottom left corner [1000, 0, 1080, 200]"
    
    result = format_for_clipboard(question, answer)
    assert "[1000" not in result
    assert "bottom left corner" in result
