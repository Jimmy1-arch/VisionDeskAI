"""
ai/response_cleaner.py

Cleans AI outputs: converts raw math symbols, standardizes bullet points,
removes duplicate sentence loops, while strictly PRESERVING structured line breaks,
bullet points, and markdown bold markers (**label:**) for UI highlighting.
"""

import re

def clean_response(text: str) -> str:
    """
    Cleans up raw markdown artifacts and converts math notation, while strictly
    preserving bullet points, labels, and paragraph structure.
    """
    if not text:
        return text

    cleaned = text
    
    # 1. Standardize bullet points at start of lines to clean bullet symbol •
    cleaned = re.sub(r'(?m)^[-*]\s+', '• ', cleaned)
    
    # Remove markdown headings (# Heading) but keep the heading text
    cleaned = re.sub(r'(?m)^#{1,6}\s*', '', cleaned)
    
    # 2. Math conversions (readable spoken & displayed formats)
    # sqrt(x) or sqrt x -> square root of x
    cleaned = re.sub(r'\bsqrt\(([^)]+)\)', r'square root of \1', cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r'\bsqrt\s+([a-zA-Z0-9]+)', r'square root of \1', cleaned, flags=re.IGNORECASE)
    
    # x^2 or x**2 -> x squared
    cleaned = re.sub(r'([a-zA-Z0-9_]+)(?:\^|\*\*)\s*2\b', r'\1 squared', cleaned)
    
    # x^3 or x**3 -> x cubed
    cleaned = re.sub(r'([a-zA-Z0-9_]+)(?:\^|\*\*)\s*3\b', r'\1 cubed', cleaned)
    
    # x^n or x**n -> x to the power of n
    cleaned = re.sub(r'([a-zA-Z0-9_]+)(?:\^|\*\*)\s*([a-zA-Z0-9_]+)', r'\1 to the power of \2', cleaned)
    
    # Multiplication: 3 * 4 -> 3 times 4
    cleaned = re.sub(r'(\d+|\b[a-zA-Z]\b)\s*\*\s*(\d+|\b[a-zA-Z]\b)', r'\1 times \2', cleaned)
    
    # Division: 1/2 -> 1 divided by 2
    cleaned = re.sub(r'(\d+)\s*/\s*(\d+)', r'\1 divided by \2', cleaned)

    # 3. Collapse repeating phrase / word-sequence loops (e.g. "phrase A phrase A phrase A")
    phrase_pattern = re.compile(r'(\b(?:\w+\s+){2,}\w+[.,!?]?)(?:\s+\1)+', re.IGNORECASE)
    prev = None
    while prev != cleaned:
        prev = cleaned
        cleaned = phrase_pattern.sub(r'\1', cleaned)

    # 4. Deduplicate repeating lines while strictly preserving paragraph & bullet structure
    lines = cleaned.split('\n')
    seen_lines = []
    for line in lines:
        stripped = line.strip()
        if not stripped:
            if seen_lines and seen_lines[-1] != '':
                seen_lines.append('')
            continue
            
        norm = re.sub(r'[^\w\s]', '', stripped).lower()
        if seen_lines and norm:
            recent_norms = [re.sub(r'[^\w\s]', '', x).lower() for x in seen_lines[-4:] if x]
            if norm in recent_norms:
                continue
            prev_norm = recent_norms[-1] if recent_norms else ""
            if prev_norm and (norm == prev_norm or (len(norm) > 18 and norm in prev_norm) or (len(prev_norm) > 18 and prev_norm in norm)):
                continue
                
        seen_lines.append(stripped)

    # 5. Trim broken trailing fragments cut off mid-sentence
    if seen_lines and len(seen_lines) > 1:
        last = seen_lines[-1]
        if not re.search(r'[.!?:\"]\s*$', last) and not last.startswith('•'):
            seen_lines.pop()

    return '\n'.join(seen_lines).strip()
