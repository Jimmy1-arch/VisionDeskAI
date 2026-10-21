import re

def clean_response(text: str) -> str:
    """
    Cleans up raw markdown symbols and converts raw math notation to natural language 
    or readable Unicode symbols while strictly preserving paragraphs and bullet points.
    """
    if not text:
        return text

    cleaned = text
    
    # 1. Headings: Remove markdown heading hashes (# Heading -> Heading)
    cleaned = re.sub(r'(?m)^#{1,6}\s+', '', cleaned)
    
    # 2. Standardize bullet points at start of line (* item or - item -> • item)
    cleaned = re.sub(r'(?m)^[\*\-]\s+', '• ', cleaned)
    
    # 3. Math conversions
    cleaned = re.sub(r'\bsqrt\(([^)]+)\)', r'square root of \1', cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r'\bsqrt\s+([a-zA-Z0-9]+)', r'square root of \1', cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r'([a-zA-Z0-9_]+)(?:\^|\*\*)\s*2\b', r'\1 squared', cleaned)
    cleaned = re.sub(r'([a-zA-Z0-9_]+)(?:\^|\*\*)\s*3\b', r'\1 cubed', cleaned)
    cleaned = re.sub(r'([a-zA-Z0-9_]+)(?:\^|\*\*)\s*([a-zA-Z0-9_]+)', r'\1 to the power of \2', cleaned)
    cleaned = re.sub(r'(\d+|\b[a-zA-Z]\b)\s*\*\s*(\d+|\b[a-zA-Z]\b)', r'\1 times \2', cleaned)
    cleaned = re.sub(r'(\d+)\s*/\s*(\d+)', r'\1 divided by \2', cleaned)

    # 4. Collapse repeating phrase / word-sequence loops (e.g. "phrase A phrase A phrase A")
    phrase_pattern = re.compile(r'(\b(?:\w+\s+){2,}\w+[.,!?]?)(?:\s+\1)+', re.IGNORECASE)
    prev = None
    while prev != cleaned:
        prev = cleaned
        cleaned = phrase_pattern.sub(r'\1', cleaned)

    # 5. Process paragraphs to deduplicate repeating sentences while PRESERVING paragraphs & bullet points
    paragraphs = cleaned.split('\n')
    cleaned_paragraphs = []
    seen_sentences = []

    for para in paragraphs:
        para_stripped = para.strip()
        if not para_stripped:
            cleaned_paragraphs.append("")
            continue
            
        sentences = re.split(r'(?<=[.!?])\s+', para_stripped)
        para_sentences = []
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
            para_sentences.append(s_str)
            
        if para_sentences:
            cleaned_paragraphs.append(" ".join(para_sentences))

    cleaned = "\n".join(cleaned_paragraphs)
    # Collapse 3+ newlines into 2
    cleaned = re.sub(r'\n{3,}', '\n\n', cleaned)
    return cleaned.strip()
