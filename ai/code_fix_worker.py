"""
ai/code_fix_worker.py

Dedicated worker for automatic code error correction using local Ollama model (qwen2.5-coder:3b).
Takes broken/buggy code, asks the coder model for the raw corrected replacement,
and provides the fixed code back for instant in-editor replacement.
"""

import os
import re
from PySide6.QtCore import QThread, Signal
import ollama
from ollama import Client
from utils.logger import setup_logger

logger = setup_logger("CodeFixWorker")

class CodeFixWorker(QThread):
    finished = Signal(dict)
    error = Signal(str)

    def __init__(self, code_snippet: str, context_hint: str = "", model_name: str = "qwen2.5-coder:3b", parent=None):
        super().__init__(parent)
        self.code_snippet = code_snippet
        self.context_hint = context_hint
        self.model = os.environ.get("OLLAMA_CODER_MODEL", model_name)
        host = os.environ.get("OLLAMA_HOST", "http://localhost:11434")
        self.client = Client(host=host)

    @staticmethod
    def clean_code(raw_output: str) -> str:
        """Strip accidental markdown formatting or conversational wrappings."""
        text = raw_output.strip()
        # Remove markdown fences like ```python ... ```
        fence_match = re.match(r"^```[a-zA-Z0-9_\-\+\#]*\r?\n([\s\S]*?)\r?\n```$", text)
        if fence_match:
            return fence_match.group(1)
        if text.startswith("```"):
            lines = text.splitlines()
            if len(lines) >= 2 and lines[-1].strip().startswith("```"):
                return "\n".join(lines[1:-1])
        return text

    @staticmethod
    def create_commented_code(orig_text: str, fixed_text: str) -> str:
        """
        Combines original and fixed code such that incorrect lines are
        kept commented out (e.g. # j+=  # [Incorrect]) and the correct
        replacement lines are inserted right below.
        """
        import difflib

        orig_lines = orig_text.splitlines()
        fixed_lines = fixed_text.splitlines()

        # Smart multi-language comment symbol detection
        if re.search(r'\b(SELECT\s+|INSERT\s+|UPDATE\s+|CREATE\s+|FROM\s+|WHERE\s+)\b', orig_text, re.IGNORECASE):
            comment_sym = "--"
        elif re.search(r'\b(def\s+|elif\s+|import\s+[a-zA-Z0-9_]+|from\s+[a-zA-Z0-9_]+\s+import|print\(|echo\s+|\$|\bNone\b|\bTrue\b|\bFalse\b|pass\b)\b', orig_text):
            comment_sym = "#"
        else:
            # Default for Java, C, C++, C#, JavaScript, TypeScript, Go, Rust, Kotlin, Swift, PHP, etc.
            comment_sym = "//"

        def norm(s):
            return re.sub(r'\s+', '', s)

        norm_orig = [norm(l) for l in orig_lines]
        norm_fixed = [norm(l) for l in fixed_lines]

        matcher = difflib.SequenceMatcher(None, norm_orig, norm_fixed)
        output = []

        for tag, i1, i2, j1, j2 in matcher.get_opcodes():
            if tag == 'equal':
                output.extend(fixed_lines[j1:j2])
            elif tag in ('replace', 'delete'):
                for orig_line in orig_lines[i1:i2]:
                    indent = len(orig_line) - len(orig_line.lstrip())
                    ws = orig_line[:indent]
                    content = orig_line[indent:]
                    output.append(f"{ws}{comment_sym} {content}  {comment_sym} [Incorrect]")
                if tag == 'replace':
                    output.extend(fixed_lines[j1:j2])
            elif tag == 'insert':
                output.extend(fixed_lines[j1:j2])

        return "\n".join(output)

    def run(self):
        logger.info(f"Starting automatic code fix with model: {self.model}")
        try:
            # Check availability or fallback
            models = self.client.list()
            model_names = [m['name'] if isinstance(m, dict) else getattr(m, 'model', getattr(m, 'name', str(m))) for m in getattr(models, 'models', [])]
            
            selected_model = self.model
            if not any(selected_model in name for name in model_names):
                # Check if qwen2.5-coder:3b or fallback exists
                for fallback in ["qwen2.5-coder:3b", "qwen2.5-coder:1.5b", "qwen2.5vl:3b"]:
                    if any(fallback in name for name in model_names):
                        selected_model = fallback
                        logger.info(f"Model {self.model} not found, falling back to {fallback}")
                        break
                else:
                    self.error.emit(f"No coder model found in Ollama. Run: ollama run {self.model}")
                    return

            system_prompt = (
                "You are an expert universal code correction engine. "
                "The user provides broken, buggy, or incomplete code in ANY programming language "
                "(Python, Java, JavaScript, TypeScript, C, C++, C#, Go, Rust, PHP, SQL, HTML/CSS, etc.). "
                "Your task is to fix all syntax errors, logical bugs, missing imports, unclosed brackets, and type issues. "
                "STRICT RULES:\n"
                "1. Detect the programming language automatically from the snippet.\n"
                "2. Output ONLY the raw corrected replacement code.\n"
                "3. Do NOT wrap in markdown code blocks (no ``` or ```python or ```java).\n"
                "4. Do NOT output any explanations, comments about what was changed, greetings, or conversational filler.\n"
                "5. Preserve the exact language syntax, indentation, and variable naming of the original code."
            )

            prompt = f"Fix this code:\n\n{self.code_snippet}"
            if self.context_hint:
                prompt += f"\n\nError / Context:\n{self.context_hint}"

            response = self.client.generate(
                model=selected_model,
                prompt=prompt,
                system=system_prompt,
                options={"temperature": 0.1}
            )

            raw_text = getattr(response, "response", response.get("response", "") if isinstance(response, dict) else str(response))
            fixed_code = self.clean_code(raw_text)

            if not fixed_code:
                self.error.emit("Model returned an empty fix.")
                return

            commented_code = self.create_commented_code(self.code_snippet, fixed_code)
            self.finished.emit({
                "success": True,
                "original": self.code_snippet,
                "clean_fixed": fixed_code,
                "fixed": commented_code,
                "model": selected_model
            })
        except Exception as e:
            logger.exception(f"Error during code fix: {e}")
            self.error.emit(str(e))
