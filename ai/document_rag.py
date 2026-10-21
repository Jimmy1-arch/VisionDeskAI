"""
ai/document_rag.py

Handles document extraction (PDF, DOCX, TXT, CSV, Code) and semantic search (RAG)
using Ollama's 'nomic-embed-text' embedding model.
"""

import os
import re
import time
import numpy as np
import ollama
from utils.logger import setup_logger

logger = setup_logger("DocumentRAG")

SUPPORTED_EXTENSIONS = (
    '.pdf', '.docx', '.txt', '.md', '.csv', '.json',
    '.py', '.log', '.html', '.xml', '.c', '.cpp', '.java', '.js'
)


def extract_document_pages(file_path: str) -> list[dict]:
    """
    Extracts text from documents into structured page units.
    Returns list of dicts: [{'page': 1, 'text': '...'}]
    """
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"Document not found: {file_path}")

    ext = os.path.splitext(file_path)[1].lower()
    pages = []

    if ext == '.pdf':
        try:
            import fitz  # PyMuPDF
            doc = fitz.open(file_path)
            for idx, page in enumerate(doc):
                text = page.get_text()
                if text.strip():
                    pages.append({'page': idx + 1, 'text': text.strip()})
            doc.close()
        except Exception as e:
            logger.warning(f"PyMuPDF failed, falling back to pypdf: {e}")
            import pypdf
            reader = pypdf.PdfReader(file_path)
            for idx, page in enumerate(reader.pages):
                text = page.extract_text() or ""
                if text.strip():
                    pages.append({'page': idx + 1, 'text': text.strip()})

    elif ext == '.docx':
        import docx
        doc = docx.Document(file_path)
        full_text = []
        for p in doc.paragraphs:
            if p.text.strip():
                full_text.append(p.text)
        for t in doc.tables:
            for row in t.rows:
                row_text = " | ".join([cell.text.strip() for cell in row.cells if cell.text.strip()])
                if row_text:
                    full_text.append(row_text)
        pages.append({'page': 1, 'text': "\n".join(full_text)})

    else:
        # Plain text, Markdown, CSV, Code, JSON, etc.
        try:
            with open(file_path, 'r', encoding='utf-8', errors='replace') as f:
                content = f.read()
        except Exception:
            with open(file_path, 'r', encoding='latin-1', errors='replace') as f:
                content = f.read()
                
        # Split into ~1500 char pseudo-pages for easier referencing
        step = 1500
        for i in range(0, max(len(content), 1), step):
            slice_text = content[i:i + step].strip()
            if slice_text:
                pages.append({'page': (i // step) + 1, 'text': slice_text})

    return pages


def chunk_pages(pages: list[dict], chunk_size: int = 650, overlap: int = 100) -> list[dict]:
    """
    Splits pages into overlapping text chunks for semantic embedding.
    """
    chunks = []
    chunk_id = 0
    for p in pages:
        page_num = p['page']
        text = p['text']
        
        # Normalize whitespace
        text = re.sub(r'[ \t]+', ' ', text)
        
        if len(text) <= chunk_size:
            chunks.append({
                'chunk_id': chunk_id,
                'page': page_num,
                'text': text
            })
            chunk_id += 1
            continue

        start = 0
        while start < len(text):
            end = start + chunk_size
            chunk_str = text[start:end].strip()
            if chunk_str:
                chunks.append({
                    'chunk_id': chunk_id,
                    'page': page_num,
                    'text': chunk_str
                })
                chunk_id += 1
            start += (chunk_size - overlap)
            
    return chunks


class DocumentRAGEngine:
    """
    Indexes documents using Ollama's nomic-embed-text model and performs
    in-memory cosine similarity retrieval for questions.
    """
    def __init__(self, model_name: str = None):
        if not model_name:
            from utils.config import ConfigManager
            model_name = ConfigManager.get_api_key("OLLAMA_EMBED_MODEL") or os.getenv("OLLAMA_EMBED_MODEL", "nomic-embed-text")
        self.model_name = model_name
        host = os.getenv("OLLAMA_HOST", "http://localhost:11434")
        self.client = ollama.Client(host=host)
        self._cache = {}  # file_path: {'mtime': float, 'chunks': list, 'embeddings': np.ndarray}

    def index_document(self, file_path: str) -> bool:
        """
        Extracts and embeds the document chunks using nomic-embed-text.
        Caches embeddings in memory so repeated queries are instant.
        """
        try:
            abs_path = os.path.abspath(file_path)
            mtime = os.path.getmtime(abs_path)

            if abs_path in self._cache and self._cache[abs_path]['mtime'] == mtime:
                logger.info(f"Using cached embeddings for: {os.path.basename(abs_path)}")
                return True

            logger.info(f"Extracting & embedding document '{os.path.basename(abs_path)}' with {self.model_name}...")
            pages = extract_document_pages(abs_path)
            if not pages:
                logger.warning(f"No readable text found in {abs_path}")
                return False

            chunks = chunk_pages(pages)
            if not chunks:
                return False

            logger.info(f"Generating embeddings for {len(chunks)} chunks using {self.model_name}...")
            embeddings_list = []
            for c in chunks:
                try:
                    res = self.client.embeddings(model=self.model_name, prompt=c['text'])
                    embeddings_list.append(res['embedding'])
                except Exception as e:
                    logger.warning(f"Embedding failed on chunk {c['chunk_id']}: {e}")
                    embeddings_list.append([0.0] * 768)

            embeddings_mat = np.array(embeddings_list, dtype=np.float32)

            self._cache[abs_path] = {
                'mtime': mtime,
                'chunks': chunks,
                'embeddings': embeddings_mat,
                'filename': os.path.basename(abs_path),
                'total_pages': len(pages)
            }
            logger.info(f"Successfully indexed '{os.path.basename(abs_path)}' ({len(chunks)} chunks).")
            return True

        except Exception as e:
            logger.error(f"Failed to index document: {e}")
            return False

    def query(self, file_path: str, question: str, top_k: int = 5) -> str:
        """
        Finds the top-K most semantically relevant chunks for the user's question
        using cosine similarity of nomic-embed-text embeddings.
        Returns a formatted context string with verified page numbers.
        """
        abs_path = os.path.abspath(file_path)
        if abs_path not in self._cache:
            success = self.index_document(abs_path)
            if not success:
                return ""

        data = self._cache[abs_path]
        chunks = data['chunks']
        doc_embeddings = data['embeddings']
        total_pages = data.get('total_pages', 1)

        # If document is small (<= 8 chunks), provide all chunks so nothing is missed
        if len(chunks) <= 8:
            return self._format_chunks(chunks, data['filename'], total_pages)

        # Check if question is a general overview or summary
        is_summary = bool(re.search(r'\b(summarize|summary|overview|about|explain this (?:document|pdf|file))\b', question, re.IGNORECASE))
        if is_summary:
            top_k = max(top_k, 7)

        # Embed user question with nomic-embed-text
        try:
            q_res = self.client.embeddings(model=self.model_name, prompt=question)
            q_vec = np.array(q_res['embedding'], dtype=np.float32)
        except Exception as e:
            logger.error(f"Failed to embed user question: {e}")
            # Fallback: return initial chunks directly
            return self._format_chunks(chunks[:top_k], data['filename'], total_pages)

        # Compute cosine similarities: dot(A, B) / (norm(A) * norm(B))
        doc_norms = np.linalg.norm(doc_embeddings, axis=1)
        q_norm = np.linalg.norm(q_vec)
        
        # Avoid division by zero
        denom = doc_norms * q_norm
        denom[denom == 0] = 1e-9
        scores = np.dot(doc_embeddings, q_vec) / denom

        top_indices = np.argsort(scores)[::-1][:top_k]
        selected_chunks = [chunks[i] for i in top_indices]

        # For summaries, also ensure first and last pages are represented
        if is_summary:
            if chunks[0] not in selected_chunks:
                selected_chunks.append(chunks[0])
            if chunks[-1] not in selected_chunks:
                selected_chunks.append(chunks[-1])

        return self._format_chunks(selected_chunks, data['filename'], total_pages)

    def _format_chunks(self, chunks: list[dict], filename: str, total_pages: int = 1) -> str:
        # Sort chunks sequentially by page number and chunk id for natural readability
        chunks_sorted = sorted(chunks, key=lambda c: (c['page'], c.get('chunk_id', 0)))
        
        # Deduplicate chunks
        seen_ids = set()
        unique_chunks = []
        for c in chunks_sorted:
            cid = c.get('chunk_id')
            if cid not in seen_ids:
                seen_ids.add(cid)
                unique_chunks.append(c)

        formatted = [
            f"=== DOCUMENT CONTEXT: {filename} (Total Pages: {total_pages}) ===",
            "NOTE: The following excerpts contain verified exact page numbers. Always cite the exact page number (e.g. Page X) in your response for the user's reference."
        ]
        for c in unique_chunks:
            formatted.append(f"--- [Page {c['page']}] ---\n{c['text']}")
        formatted.append("=== END OF DOCUMENT CONTEXT ===")
        return "\n\n".join(formatted)


# Global singleton instance
rag_engine = DocumentRAGEngine()
