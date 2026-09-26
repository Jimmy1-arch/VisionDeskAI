import pytest
from ai.response_cleaner import clean_response

def test_clean_markdown_bold_italic():
    text = "Here is **bold text** and *italic text* and __another bold__."
    cleaned = clean_response(text)
    assert cleaned == "Here is bold text and italic text and another bold."

def test_clean_markdown_headings_and_lists():
    text = "# Main Heading\n## Subheading\n- Item 1\n* Item 2"
    cleaned = clean_response(text)
    assert cleaned == "Main Heading\nSubheading\nItem 1\nItem 2"

def test_preserve_legitimate_underscores_and_hyphens():
    text = "The variable is called snake_case_var and the hyphenated-word is fine."
    cleaned = clean_response(text)
    assert cleaned == "The variable is called snake_case_var and the hyphenated-word is fine."

def test_clean_math_expressions():
    text = "The sqrt(25) + 3^2 is what? And what about 4**3?"
    cleaned = clean_response(text)
    assert cleaned == "The square root of 25 + 3 squared is what? And what about 4 cubed?"
    
    text = "Also 5^n and 3 * 4 and 10 / 2."
    cleaned = clean_response(text)
    assert cleaned == "Also 5 to the power of n and 3 times 4 and 10 divided by 2."

def test_preserve_code_pointers():
    text = "The code is `int *ptr = &val;`"
    cleaned = clean_response(text)
    # Should strip backticks if it were matching bold, but backticks aren't stripped currently.
    # Asterisk shouldn't be converted to "times".
    assert cleaned == "The code is `int *ptr = &val;`"

def test_mixed_prose_and_math():
    text = "To find the area, calculate pi * r^2. Wait, 3.14 * r**2."
    cleaned = clean_response(text)
    assert cleaned == "To find the area, calculate pi * r squared. Wait, 3.14 times r squared." # 3.14 * r**2 -> 3.14 * r squared -> Wait, 3.14 won't match \d+ because of the dot.
    # Actually (\d+) matching 14, wait.
    # Let's see what happens to 3.14 * r**2. The digits are 14. 
    # It might become "3.14 times r squared". That's fine.
