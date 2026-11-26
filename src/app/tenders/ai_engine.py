import logging
import os
import re
from pathlib import Path
from dotenv import load_dotenv
from google import genai

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[3]
load_dotenv(PROJECT_ROOT / "config" / ".env")

GEMINI_MODEL = "gemini-3.8-flash"
VERDICT_PATTERN = re.compile(r"^\s*(MISMATCH|MATCH)\b[\s:.,-]*(.*)$", re.IGNORECASE | re.DOTALL)


def _live_api_key():
    key = os.getenv("GEMINI_API_KEY")
    if not key or key == "your_gemini_api_key_here":
        return None
    return key


def parse_verdict(text: str):
    """Return (is_compliant, note). is_compliant is None when the reply has no clear verdict."""
    match = VERDICT_PATTERN.match(text or "")
    if not match:
        return None, "AI reply unclear; manual review advised."
    is_match = match.group(1).upper() == "MATCH"
    return is_match, (match.group(2).strip() or match.group(1).upper())[:255]


def _local_check(requested_item_name: str, quote):
    keyword = requested_item_name.lower().split()[0]
    if keyword in quote.quoted_item_description.lower():
        return True, "Verified match (Local Rule Check)."
    return False, f"WARNING: Quoted item '{quote.quoted_item_description}' may not match '{requested_item_name}'."


def _failure_note(error: Exception):
    message = str(error)
    if re.search(r"\b503\b", message):
        return "Gemini is temporarily busy (503). Retry later; manual review advised."
    if re.search(r"\b429\b", message):
        return "Gemini rate limit reached (429). Retry later; manual review advised."
    if re.search(r"\b404\b", message):
        return "Gemini model unavailable (404). Check the configured model; manual review advised."
    if re.search(r"\b(401|403)\b", message):
        return "Gemini rejected the API key or model access (401/403). Check configuration."
    return f"AI check unavailable ({type(error).__name__}); manual review advised."


def evaluate_quotations(requested_item_name: str, quotes: list):
    if not quotes:
        return []

    api_key = _live_api_key()
    if api_key is None:
        for q in quotes:
            q.is_compliant, q.ai_flag_notes = _local_check(requested_item_name, q)
        return sorted(quotes, key=lambda x: x.total_price)

    try:
        client = genai.Client(api_key=api_key)
    except Exception as error:
        logger.exception("Could not initialize Gemini client; using manual review")
        for q in quotes:
            q.is_compliant = None
            q.ai_flag_notes = _failure_note(error)
        return sorted(quotes, key=lambda x: x.total_price)

    for q in quotes:
        prompt = (
            f"You are an MCIA procurement auditor. Requested item: '{requested_item_name}'. "
            f"Supplier quoted: '{q.quoted_item_description}' at MUR {q.total_price}. "
            "Reply with MATCH or MISMATCH as the first word, then one short sentence (max 15 words) "
            "explaining any discrepancy."
        )
        try:
            response = client.models.generate_content(model=GEMINI_MODEL, contents=prompt)
            q.is_compliant, q.ai_flag_notes = parse_verdict(response.text)
        except Exception as error:
            logger.exception("Gemini quotation evaluation failed; using manual review")
            q.is_compliant = None
            q.ai_flag_notes = _failure_note(error)

    return sorted(quotes, key=lambda x: x.total_price)
