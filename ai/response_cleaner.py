import re

def clean_response(text: str) -> str:
    """
    Cleans up raw markdown symbols and converts raw math notation to natural language 
    or readable Unicode symbols so that TTS reads it naturally and UI displays it cleanly.
    """
    if not text:
        return text

    cleaned = text
    
    # 1. Strip markdown emphasis/heading symbols
    # Remove ** or __ for bold
    cleaned = re.sub(r'(?<!\w)(?:\*\*|__)(.*?)(?:\*\*|__)(?!\w)', r'\1', cleaned)
    # Remove * or _ for italics (require no spaces inside to avoid matching `3 * 4 + 5 * 6` as italics)
    cleaned = re.sub(r'(?<!\w)\*(?!\s)([^\*]+?)(?<!\s)\*(?!\w)', r'\1', cleaned)
    cleaned = re.sub(r'(?<!\w)_(?!\s)([^_]+?)(?<!\s)_(?!\w)', r'\1', cleaned)
    
    # Remove markdown headings (# Heading)
    cleaned = re.sub(r'(?m)^#{1,6}\s+', '', cleaned)
    
    # Remove bullet points (-, *) at start of lines
    cleaned = re.sub(r'(?m)^[-*]\s+', '', cleaned)
    
    # 2. Math conversions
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
    # Only replace if surrounded by digits or single letters to avoid breaking code like `int *ptr`
    cleaned = re.sub(r'(\d+|\b[a-zA-Z]\b)\s*\*\s*(\d+|\b[a-zA-Z]\b)', r'\1 times \2', cleaned)
    
    # Division: 1/2 -> 1 divided by 2
    # Only replace if both sides are digits
    cleaned = re.sub(r'(\d+)\s*/\s*(\d+)', r'\1 divided by \2', cleaned)

    # 3. Collapse repeating phrase / word-sequence loops (e.g. "phrase A phrase A phrase A")
    phrase_pattern = re.compile(r'(\b(?:\w+\s+){2,}\w+[.,!?]?)(?:\s+\1)+', re.IGNORECASE)
    prev = None
    while prev != cleaned:
        prev = cleaned
        cleaned = phrase_pattern.sub(r'\1', cleaned)

    # 4. Deduplicate repeating sentences
    sentences = re.split(r'(?<=[.!?])\s+', cleaned.strip())
    seen_sentences = []
    for s in sentences:
        s_str = s.strip()
        if not s_str:
            continue
        norm = re.sub(r'[^\w\s]', '', s_str).lower()
        if not norm:
            continue
        if seen_sentences:
            recent_norms = [re.sub(r'[^\w\s]', '', x).lower() for x in seen_sentences[-4:]]
            if norm in recent_norms:
                continue
            prev_norm = recent_norms[-1]
            if norm == prev_norm or (len(norm) > 15 and norm in prev_norm) or (len(prev_norm) > 15 and prev_norm in norm):
                continue
        seen_sentences.append(s_str)

    # 5. Trim broken trailing fragments cut off mid-sentence
    if seen_sentences and len(seen_sentences) > 1:
        last = seen_sentences[-1]
        if not re.search(r'[.!?][\"\')]*$', last):
            seen_sentences.pop()

    cleaned = ' '.join(seen_sentences)
    return cleaned.strip()
