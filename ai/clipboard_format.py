import re

INCLUDE_HEADER_IN_CLIPBOARD = True

def format_for_clipboard(question: str, answer: str) -> str:
    """
    Formats the AI's answer for the clipboard, optionally including the original question.
    Strips internal coordinates and formats lists cleanly.
    """
    # Strip coordinate markers if they exist, e.g., [100, 200, 300, 400]
    clean_answer = re.sub(r'\[\d+(?:,\s*\d+)*\]', '', answer).strip()
    
    # Try to clean up lists if they are run-on: insert newline before "1. ", "2. ", etc.
    # We only insert a newline if there isn't one already.
    clean_answer = re.sub(r'(?<!\n)(?=\b\d+\.\s)', '\n', clean_answer).strip()
    
    # Remove any trailing spaces on lines caused by the insertion
    clean_answer = '\n'.join([line.rstrip() for line in clean_answer.split('\n')])

    if INCLUDE_HEADER_IN_CLIPBOARD:
        return f"Question: {question.strip()}\nAnswer:\n{clean_answer}"
    
    return clean_answer
