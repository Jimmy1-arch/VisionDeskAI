"""
ai/youtube_suggestions.py

Fetches aligned YouTube tutorial suggestions and thumbnail previews for AI responses,
including contextual awareness for multi-turn follow-up questions.
"""

import os
import io
import re
import json
import base64
import string
import urllib.request
import urllib.parse
from PIL import Image
from utils.logger import setup_logger

logger = setup_logger("YouTubeSuggestions")

STOP_WORDS = {
    "what", "is", "an", "a", "the", "how", "to", "do", "explain", "me", "tell",
    "about", "why", "who", "when", "where", "can", "you", "i", "my", "in", "on",
    "at", "for", "with", "by", "of", "and", "or", "but", "it", "its", "are", "was",
    "were", "be", "been", "being", "have", "has", "had", "this", "that", "these",
    "those", "does", "did", "will", "would", "should", "could", "please", "give",
    "show", "some", "any", "all", "which", "there", "their", "from", "as", "if"
}

GENERIC_QUESTIONS = {
    "what is this", "what is that", "what is it", "whats this", "what's this",
    "what are these", "what are those", "explain this", "explain that",
    "tell me about this", "describe this", "identify this", "what am i looking at",
    "what does this show", "what does this mean", "what is this image",
    "what is here", "what's here", "help me with this", "how to solve this",
    "what do you see", "analyze this"
}

def extract_subject_from_answer(answer: str) -> str:
    """
    Extracts the core subject or entity being described from the AI's answer.
    Essential when the user asks a generic query (e.g. 'what is this?').
    """
    if not answer:
        return ""
    # Strip markdown and bracketed tags
    clean_ans = re.sub(r'\[\[.*?\]\]', '', answer)
    clean_ans = re.sub(r'[*_`#\[\]]', '', clean_ans).strip()
    clean_ans = re.sub(r'<[^>]+>', '', clean_ans).strip()
    first_sentence = clean_ans.split('.')[0].strip() if clean_ans else ""
    
    # Common identification patterns in vision answers
    m = re.search(r'\b(?:shows|displays|features|depicts|presents|represents|appears to be|is|are)\s+(?:an?|the)?\s*([^,;.\n]+)', first_sentence, re.IGNORECASE)
    if m:
        subj = m.group(1).strip()
        subj_words = subj.split()
        if len(subj_words) > 7:
            subj = " ".join(subj_words[:6])
        if len(subj) > 3:
            return subj
            
    # Fallback: extract key words from first sentence
    words = [w.strip(string.punctuation) for w in first_sentence.split()]
    meaningful = [w for w in words if w and w.lower() not in STOP_WORDS and len(w) > 2]
    if meaningful:
        return " ".join(meaningful[:5])
        
    return ""

def build_youtube_query(question: str, conversation_history: list = None, answer: str = "") -> str:
    """
    Constructs an optimal, context-aware YouTube search query.
    If the question is generic (e.g. 'what is this?'), uses the subject identified in the AI answer.
    For follow-ups, incorporates parent topic context.
    """
    clean_q = re.sub(r'\[Image Attached\]|📎\s*\[Image Attached\]|\[Image\]', '', question).strip()
    
    q_words = [w.strip(string.punctuation).lower() for w in clean_q.split()]
    q_keywords = [w for w in q_words if w and w not in STOP_WORDS and len(w) > 2]
    q_norm = clean_q.lower().strip(string.punctuation)
    
    is_generic = not q_keywords or q_norm in GENERIC_QUESTIONS
    subject_from_answer = extract_subject_from_answer(answer)
    
    if is_generic:
        if subject_from_answer:
            return f"{subject_from_answer} tutorial"
        if conversation_history:
            for msg in reversed(conversation_history):
                if msg.get("role") == "assistant":
                    past_subj = extract_subject_from_answer(msg.get("content", ""))
                    if past_subj:
                        return f"{past_subj} tutorial"
                    
    if conversation_history:
        root_query = ""
        for msg in conversation_history:
            if msg.get("role") == "user":
                cand = re.sub(r'\[Image Attached\]|📎\s*\[Image Attached\]|\[Image\]', '', msg.get("content", "")).strip()
                if cand:
                    root_query = cand
                    break
        root_words = [w.strip(string.punctuation).lower() for w in root_query.split()]
        root_keywords = [w for w in root_words if w and w not in STOP_WORDS and len(w) > 2]
        
        if not root_keywords:
            for msg in conversation_history:
                if msg.get("role") == "assistant":
                    past_subj = extract_subject_from_answer(msg.get("content", ""))
                    if past_subj:
                        root_keywords = [w.lower() for w in past_subj.split() if w.lower() not in STOP_WORDS]
                        break
                        
        q_lower = clean_q.lower()
        has_root_keyword = any(kw in q_lower for kw in root_keywords)
        if not has_root_keyword and root_keywords:
            topic_context = " ".join(root_keywords[:3])
            return f"{topic_context} {clean_q}"
            
    if q_keywords:
        if not any(term in clean_q.lower() for term in ("tutorial", "guide", "how to", "explained")):
            return f"{clean_q} tutorial"
        return clean_q
        
    if subject_from_answer:
        return f"{subject_from_answer} tutorial"
        
    return clean_q or "tutorial"

import concurrent.futures

def fetch_single_thumbnail(vid: str) -> str:
    """Fetch and encode a single thumbnail with quick timeout."""
    for thumb_res in ('mqdefault', 'hqdefault'):
        try:
            thumb_req = urllib.request.Request(
                f'https://img.youtube.com/vi/{vid}/{thumb_res}.jpg',
                headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'}
            )
            resp = urllib.request.urlopen(thumb_req, timeout=2.5)
            raw_bytes = resp.read()
            if len(raw_bytes) < 1000:
                continue
            
            with Image.open(io.BytesIO(raw_bytes)) as pil_img:
                pil_img.load()
                buf = io.BytesIO()
                pil_img.convert('RGB').save(buf, format='JPEG', quality=80)
                b64_img = base64.b64encode(buf.getvalue()).decode('utf-8')
                return f'<img src="data:image/jpeg;base64,{b64_img}" width="160" height="90" style="border-radius: 4px;"><br>'
        except Exception:
            continue
    return ""

def get_youtube_suggestions_html(question: str, conversation_history: list = None, max_results: int = 2, answer: str = "") -> str:
    """
    Searches YouTube for tutorials matching the query, validates and encodes thumbnails in parallel,
    and returns rich HTML ready to append to speech bubble output.
    """
    enable_yt = os.getenv("ENABLE_YOUTUBE_SUGGESTIONS", "true").strip().lower() in ("true", "1", "yes")
    if not enable_yt:
        return ""
        
    search_query = build_youtube_query(question, conversation_history, answer=answer)
    logger.info(f"Searching YouTube suggestions for: '{search_query}'")
    
    try:
        query_encoded = urllib.parse.quote(search_query)
        req = urllib.request.Request(
            f'https://www.youtube.com/results?search_query={query_encoded}',
            headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'}
        )
        html = urllib.request.urlopen(req, timeout=3.5).read().decode('utf-8', errors='ignore')
        
        match = re.search(r'ytInitialData\s*=\s*({.+?});</script>', html)
        if not match:
            logger.warning("Could not parse ytInitialData from YouTube search results")
            return ""
            
        data = json.loads(match.group(1))
        contents = data['contents']['twoColumnSearchResultsRenderer']['primaryContents']['sectionListRenderer']['contents'][0]['itemSectionRenderer']['contents']
        
        videos = []
        for item in contents:
            if 'videoRenderer' in item:
                vid = item['videoRenderer'].get('videoId')
                if not vid:
                    continue
                title_runs = item['videoRenderer'].get('title', {}).get('runs', [])
                if not title_runs:
                    continue
                title = title_runs[0].get('text', '')
                videos.append((vid, title))
                if len(videos) >= max_results:
                    break
                    
        if not videos:
            return ""

        # Fetch thumbnails concurrently to avoid 10s sequential delays
        thumbnails = {}
        with concurrent.futures.ThreadPoolExecutor(max_workers=len(videos)) as executor:
            future_to_vid = {executor.submit(fetch_single_thumbnail, v[0]): v[0] for v in videos}
            for future in concurrent.futures.as_completed(future_to_vid):
                vid = future_to_vid[future]
                try:
                    thumbnails[vid] = future.result()
                except Exception:
                    thumbnails[vid] = ""
                    
        yt_html = "<br><br><b style='color: #FF5555;'>Suggested Videos:</b><br>"
        for vid, title in videos:
            img_tag = thumbnails.get(vid, "")
            if img_tag:
                yt_html += f'<br><a href="https://www.youtube.com/watch?v={vid}">{img_tag}</a><a href="https://www.youtube.com/watch?v={vid}" style="color: #66B2FF; text-decoration: none;">▶ {title}</a><br>'
            else:
                yt_html += f'<br><a href="https://www.youtube.com/watch?v={vid}" style="color: #66B2FF; text-decoration: none;">▶ <b style="color: #FF5555;">[YouTube]</b> {title}</a><br>'

        logger.info(f"Successfully attached {len(videos)} YouTube video suggestions")
        return yt_html
    except Exception as e:
        logger.error(f"Failed to fetch YouTube suggestions: {e}")
        return ""
