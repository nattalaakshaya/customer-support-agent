"""LLM helpers (Groq). Plain-text/JSON prompts only (no function calling) so we avoid
the tool-call errors the hackathon brief warns about. Falls back to a second model."""
import os, re, json, logging
from dotenv import load_dotenv
from groq import Groq

load_dotenv()
log = logging.getLogger("echo.llm")
MODELS = ["openai/gpt-oss-120b", "qwen/qwen3-32b"]
_groq = None

CATEGORIES = {
    "login_crash": ["login", "log in", "otp", "sign in", "nullpointer", "session"],
    "payment_pending": ["pending", "debited", "deducted", "paise", "refund", "bank_timeout", "money kattindi", "stuck"],
    "face_id": ["face id", "biometric", "localizedreason", "fingerprint"],
    "background_kill": ["background", "notification", "battery", "autostart", "not sync", "doesn't sync", "sync nahi"],
    "low_memory": ["outofmemory", "statement", "pdf", "very slow", "old phone", "low-ram", "freez"],
    "ssl_connection": ["ssl", "secure connection", "handshake", "certificate", "connect to server"],
    "db_corruption": ["malformed", "corrupt", "database"],
    "payment_crash": ["tap pay", "payment sheet", "confirm payment", "upi lite", "crash on payment"],
}


def categorize(text: str) -> str:
    t = (text or "").lower()
    best, score = "other", 0
    for cat, words in CATEGORIES.items():
        s = sum(1 for w in words if w in t)
        if s > score:
            best, score = cat, s
    return best


def groq() -> Groq:
    global _groq
    if _groq is None:
        key = os.getenv("GROQ_API_KEY")
        if not key:
            raise RuntimeError("GROQ_API_KEY is missing in your .env file")
        _groq = Groq(api_key=key)
    return _groq


def chat(messages, temperature=0.3, max_tokens=1500) -> str:
    last = None
    for model in MODELS:
        try:
            r = groq().chat.completions.create(model=model, messages=messages,
                                               temperature=temperature, max_tokens=max_tokens)
            txt = re.sub(r"<think>.*?</think>", "", r.choices[0].message.content or "", flags=re.S).strip()
            if txt:
                return txt
        except Exception as e:
            last = e
            log.warning("model %s failed: %s", model, e)
    raise RuntimeError(f"All LLM models failed: {last}")


def _json(text, default):
    m = re.search(r"\{.*\}", text or "", flags=re.S)
    if not m:
        return default
    try:
        return {**default, **json.loads(m.group(0))}
    except Exception:
        return default


def analyze_message(message: str) -> dict:
    default = {"mood": 3, "language": "English", "tech_level": "intermediate", "wants_human": False}
    prompt = (
        "Analyse this customer support message. Reply with ONLY a JSON object with keys: "
        "mood (integer 1=calm .. 5=very angry/frustrated), language (English, Hindi or Telugu; romanized Hindi/Telugu counts), "
        "tech_level (beginner, intermediate or expert, judged from vocabulary), wants_human (true if they ask for a human/manager).\n\n"
        f"Message: {message}")
    try:
        out = _json(chat([{"role": "user", "content": prompt}], temperature=0, max_tokens=800), default)
        out["mood"] = max(1, min(5, int(out["mood"])))
        return out
    except Exception as e:
        log.warning("analyze failed: %s", e)
        return default


def generate_reply(system: str, history: list, message: str) -> str:
    msgs = [{"role": "system", "content": system}] + history[-8:] + [{"role": "user", "content": message}]
    return chat(msgs, temperature=0.4, max_tokens=1200)


def summarize_ticket(transcript: str) -> dict:
    default = {"summary": transcript[-400:], "problem": "", "fix": ""}
    prompt = (
        "Summarize this support chat. Reply with ONLY JSON with keys: summary (2 sentences: issue, device/environment if known, "
        "what was tried, outcome, customer mood), problem (one short line), fix (the fix that worked, or empty string).\n\n" + transcript)
    return _json(chat([{"role": "user", "content": prompt}], temperature=0.1), default)


def reflect_lesson(transcript: str, solved: bool) -> str:
    prompt = (
        f"You are a support agent reviewing your own chat. The issue was {'solved' if solved else 'NOT solved'}. "
        "Write ONE short lesson (max 25 words) for your future self about what to do differently or keep doing. "
        "Start with 'Next time'.\n\n" + transcript)
    return chat([{"role": "user", "content": prompt}], temperature=0.3, max_tokens=500)


def handoff_summary(customer_id: str, memories: list, transcript: str) -> str:
    mem = "\n".join("- " + m["text"] for m in memories[:12])
    prompt = ("Write a handoff note for a human support agent (max 90 words): who the customer is, history, what was tried today, "
              "mood, and recommended next step. The customer must not have to repeat themselves.\n\n"
              f"Customer id: {customer_id}\nMemories:\n{mem}\n\nToday's chat:\n{transcript}")
    return chat([{"role": "user", "content": prompt}], max_tokens=600)


def insights_report(memories: list, stats: str) -> str:
    mem = "\n".join("- " + m["text"] for m in memories[:60])
    prompt = ("You are a product analyst. From these customer support memories and stats, write a short report for the product team: "
              "1) Top 3 bugs hurting customers most (with bug IDs if present), 2) which customer segments are most frustrated, "
              "3) one recommended action per bug. Use bullets, max 180 words.\n\n"
              f"Stats:\n{stats}\n\nMemories:\n{mem}")
    return chat([{"role": "user", "content": prompt}], max_tokens=1500)


def help_article(problem: str, fix: str, times: int) -> str:
    prompt = (f"Write a short help-centre article (title, 'Symptoms', 'Fix' as numbered steps, 'Still stuck?') for a UPI payments app.\n"
              f"Problem: {problem}\nFix: {fix}\nThis fix has worked for {times} customers. Plain simple English, max 150 words.")
    return chat([{"role": "user", "content": prompt}], max_tokens=1200)
