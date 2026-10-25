import re

def clean_response(text: str) -> str:
    """
    Cleans up raw markdown symbols and converts raw math notation to natural language 
    or readable Unicode symbols while strictly preserving paragraphs and bullet points.
    """
    if not text:
        return text

    yt_tag = "[[YT_SUGGESTIONS_HTML]]"
    if yt_tag in text:
        parts = text.split(yt_tag, 1)
        return clean_response(parts[0]) + yt_tag + parts[1]

    # Protect code blocks and inline code from destructive math/symbol replacements and space collapsing
    code_blocks = []
    def save_fenced_block(m):
        idx = len(code_blocks)
        full_block = m.group(0)
        # Ensure it has closing fence if it was truncated or unclosed
        if not full_block.rstrip().endswith("```"):
            full_block = full_block.rstrip() + "\n```"
        code_blocks.append(full_block)
        return f"\n\n__CODE_BLOCK_PLACEHOLDER_{idx}__\n\n"

    # Match fenced code blocks (```...``` or unclosed ```... at end of text)
    cleaned = re.sub(r'```[^\n]*\n?.*?(?:```|$)', save_fenced_block, text, flags=re.DOTALL)

    inline_codes = []
    def save_inline_code(m):
        idx = len(inline_codes)
        inline_codes.append(m.group(0))
        return f"__INLINE_CODE_PLACEHOLDER_{idx}__"

    cleaned = re.sub(r'`[^`\n]+`', save_inline_code, cleaned)
    
    # 1. LaTeX Spacing commands: \, \: \; \! \quad \qquad \ 
    cleaned = re.sub(r'\\(?:quad|qquad|[,;!\s])', ' ', cleaned)
    
    # 2. LaTeX text wrappers: \text{...}, \mathrm{...}, \mathbf{...}, \mathit{...}, etc.
    cleaned = re.sub(r'\\(?:text|mathrm|mathbf|mathit|textbf|textit|operatorname)\{([^}]*)\}', r'\1', cleaned)
    
    # 3. Fractions \frac{a}{b} -> a/b
    cleaned = re.sub(r'\\frac\{([^}]*)\}\{([^}]*)\}', r'\1/\2', cleaned)
    
    # 4. Roots \sqrt[n]{x} -> nth root of x, \sqrt{x} -> square root of x
    cleaned = re.sub(r'\\sqrt\[([^\]]*)\]\{([^}]*)\}', r'\1-th root of \2', cleaned)
    cleaned = re.sub(r'\\sqrt\{([^}]*)\}', r'square root of \1', cleaned)
    cleaned = re.sub(r'\\sqrt\b', 'square root of ', cleaned)
    
    # 5. LaTeX / math delimiters \(, \), \[, \], $$, $
    cleaned = re.sub(r'\\\(|\\\)', '', cleaned)
    cleaned = re.sub(r'\\\[|\\\]', '', cleaned)
    cleaned = re.sub(r'\$\$|\$', '', cleaned)
    
    # 6. Common LaTeX math symbols to Unicode
    latex_symbols = {
        r'\\times': '×',
        r'\\cdot': '·',
        r'\\approx': '≈',
        r'\\pm': '±',
        r'\\mp': '∓',
        r'\\le(?:q)?': '≤',
        r'\\ge(?:q)?': '≥',
        r'\\neq': '≠',
        r'\\sim': '~',
        r'\\infty': '∞',
        r'\\(?:degree|circ)': '°',
        r'\\pi': 'π',
        r'\\alpha': 'α',
        r'\\beta': 'β',
        r'\\theta': 'θ',
        r'\\lambda': 'λ',
        r'\\mu': 'µ',
        r'\\sigma': 'σ',
        r'\\to': '→',
        r'\\rightarrow': '→',
    }
    for k, v in latex_symbols.items():
        cleaned = re.sub(k + r'\b', v, cleaned)
    
    # 7. Superscripts like ^2 -> ², ^3 -> ³, etc.
    superscripts = {'0': '⁰', '1': '¹', '2': '²', '3': '³', '4': '⁴', '5': '⁵', '6': '⁶', '7': '⁷', '8': '⁸', '9': '⁹', '+': '⁺', '-': '⁻'}
    def replace_sup(m):
        inner = m.group(1) or m.group(2)
        return ''.join(superscripts.get(c, c) for c in inner)
    cleaned = re.sub(r'\^\{([0-9+-]+)\}', replace_sup, cleaned)
    cleaned = re.sub(r'\^([0-9])', replace_sup, cleaned)

    # 8. Unescape escaped characters: \* \_ \# \. \% \$ \& \{ \} \" \'
    cleaned = re.sub(r'\\([*_.#%${}\[\]()\'\"])', r'\1', cleaned)
    
    # 9. Clean any remaining backslashes completely (convert Windows drive letters C:\ to C:/ first)
    cleaned = re.sub(r'([A-Za-z]):\\', r'\1:/', cleaned)
    cleaned = cleaned.replace('\\', '')
    
    # Fix spaces before punctuation (e.g. "m/s² ." -> "m/s².")
    cleaned = re.sub(r'[ \t]+([.,;:!?])', r'\1', cleaned)
    # Collapse multiple spaces while preserving line breaks
    cleaned = re.sub(r'[ \t]{2,}', ' ', cleaned)

    # 10. Headings: Convert markdown headings to bold titles (### Heading -> **Heading**)
    cleaned = re.sub(r'(?m)^#{1,6}\s+(.+)$', r'**\1**', cleaned)
    
    # 11. Standardize bullet points at start of line (* item or - item -> • item)
    cleaned = re.sub(r'(?m)^[\*\-]\s+', '• ', cleaned)
    
    # 12. Math conversions (natural speech)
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

    # Restore inline code
    for idx, incode in enumerate(inline_codes):
        cleaned = cleaned.replace(f"__INLINE_CODE_PLACEHOLDER_{idx}__", incode)

    # Restore fenced code blocks
    for idx, block in enumerate(code_blocks):
        cleaned = cleaned.replace(f"__CODE_BLOCK_PLACEHOLDER_{idx}__", block)

    return cleaned.strip()
