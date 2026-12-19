"""Hindsight memory layer for Echo.
Three banks:
  customers     - one memory space for all customers, separated by tag  customer:<id>
  global_fixes  - fixes that worked, shared across all customers  (collective learning)
  agent_journal - the agent's own lessons + lessons taught by human agents
"""
import os, logging
from dotenv import load_dotenv
from hindsight_client import Hindsight

load_dotenv()
log = logging.getLogger("echo.memory")

CUSTOMERS, GLOBAL, JOURNAL = "customers", "global_fixes", "agent_journal"
MISSIONS = {
    CUSTOMERS: "Remember each customer's device, OS, app version, language, tech level, past tickets, frustration and which fixes worked.",
    GLOBAL: "Remember which fixes solved which problems across all customers and how many times each fix worked.",
    JOURNAL: "Remember lessons the support agent learned from its own mistakes and from human agents.",
}
_client = None


def client() -> Hindsight:
    global _client
    if _client is None:
        url = os.getenv("HINDSIGHT_URL")
        if not url:
            raise RuntimeError("HINDSIGHT_URL is missing in your .env file")
        _client = Hindsight(base_url=url, api_key=os.getenv("HINDSIGHT_API_KEY") or None)
    return _client


def ensure_banks():
    for bank, mission in MISSIONS.items():
        try:
            client().create_bank(bank_id=bank, name=bank, mission=mission)
        except Exception as e:  # bank may already exist
            log.info("create_bank(%s): %s", bank, e)


def tag(customer_id: str) -> str:
    return f"customer:{customer_id}"


# ---------- RECALL ----------
def _recall(bank, query, tags=None, max_tokens=1500, budget="mid"):
    kw = dict(bank_id=bank, query=query, max_tokens=max_tokens, budget=budget)
    if tags:
        kw.update(tags=tags, tags_match="any_strict")  # strict = never leak other customers' memories
    try:
        res = client().recall(**kw)
        return [{"text": r.text, "type": r.type, "context": r.context} for r in res.results]
    except Exception as e:
        log.error("recall failed on %s: %s", bank, e)
        return []


def recall_customer(customer_id, query, max_tokens=1800):
    return _recall(CUSTOMERS, query, tags=[tag(customer_id)], max_tokens=max_tokens)


def recall_global(query, max_tokens=900):
    return _recall(GLOBAL, query, max_tokens=max_tokens)


def recall_journal(query, max_tokens=700):
    return _recall(JOURNAL, query, max_tokens=max_tokens)


def recall_everyone(query, max_tokens=6000):
    return _recall(CUSTOMERS, query, max_tokens=max_tokens, budget="high")


# ---------- RETAIN ----------
def save_customer_memory(customer_id, content, category=None, document_id=None, context="support ticket"):
    tags = [tag(customer_id)] + ([f"category:{category}"] if category else [])
    client().retain(bank_id=CUSTOMERS, content=content, context=context, tags=tags, document_id=document_id)


def save_global_fix(category, content):
    # fixed document_id => a newer version REPLACES the old one (memory fading / updating)
    client().retain(bank_id=GLOBAL, content=content, context="verified fix",
                    tags=[f"category:{category}"], document_id=f"fix-{category}")


def save_journal(content, document_id=None, context="agent lesson"):
    client().retain(bank_id=JOURNAL, content=content, context=context, document_id=document_id)


# ---------- MEMORY PASSPORT ----------
def _get(o, k):
    return o.get(k) if isinstance(o, dict) else getattr(o, k, None)


def list_customer_memories(customer_id, limit=100):
    resp = client().list_memories(bank_id=CUSTOMERS, tags=[tag(customer_id)], tags_match="any_strict", limit=limit)
    out = []
    for i in (_get(resp, "items") or []):
        out.append({"id": _get(i, "id"), "text": _get(i, "text"), "document_id": _get(i, "document_id"),
                    "type": _get(i, "fact_type") or _get(i, "type")})
    return out


def delete_document(document_id):
    client().delete_documents(bank_id=CUSTOMERS, document_ids=[document_id])


def forget_customer(customer_id):
    client().delete_documents(bank_id=CUSTOMERS, tags=[tag(customer_id)], tags_match="any_strict")
