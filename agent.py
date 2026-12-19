"""The Echo support agent: recall -> adapt -> reply -> learn."""
import re, datetime as dt
import memory as mem
import intelligence as ai
import store

REPEAT_ESCALATE = 3


def _prior_frustration(texts):
    vals = [int(x) for t in texts for x in re.findall(r"frustration (\d)/5", t)]
    return max(vals) if vals else 0


def _profile(texts):
    for t in texts:
        m = re.search(r"Prefers (\w+)\. Tech level: (\w+)", t)
        if m:
            return m.group(1), m.group(2)
    return None, None


def _confidence(global_hits, own_fix):
    best = 0
    for g in global_hits:
        m = re.search(r"worked (\d+) times", g["text"])
        if m:
            best = max(best, int(m.group(1)))
    return min(95, 40 + 10 * min(best, 4) + (10 if own_fix else 0))


def reply(customer_id: str, message: str, history: list, memory_on: bool = True) -> dict:
    """Main entry point used by the UI.
    Returns dict: reply, memories_used, analysis, category, escalate, churn_risk, confidence, repeat_count"""
    analysis = ai.analyze_message(message)
    category = ai.categorize(message)
    used, cust, glob, jour = [], [], [], []
    repeat, prior, own_fix = 1, 0, False

    if memory_on:
        cust = mem.recall_customer(customer_id, f"{message} past tickets, device, frustration, fixes that worked")
        glob = mem.recall_global(message)
        jour = mem.recall_journal(message)
        tickets = [m["text"] for m in cust if "Ticket" in m["text"] or "[live]" in m["text"]]
        repeat = 1 + sum(1 for t in tickets if ai.categorize(t) == category and category != "other")
        own_fix = any(ai.categorize(t) == category and "Resolved: True" in t for t in tickets)
        prior = _prior_frustration([m["text"] for m in cust])
        used = ([{"source": "Customer memory", "text": m["text"]} for m in cust[:6]]
                + [{"source": "Fixes that worked for others", "text": m["text"]} for m in glob[:3]]
                + [{"source": "Agent's own lessons", "text": m["text"]} for m in jour[:3]])

    stored_lang, stored_tech = _profile([m["text"] for m in cust])
    language = stored_lang or analysis["language"]
    tech = stored_tech or analysis["tech_level"]
    mood = analysis["mood"]
    confidence = _confidence(glob, own_fix) if memory_on else 30
    churn = memory_on and (repeat >= REPEAT_ESCALATE or (repeat >= 2 and prior >= 4) or (mood >= 4 and prior >= 4))
    escalate = bool(analysis["wants_human"] or churn or (confidence < 50 and repeat >= 2))

    tone = ("The customer is upset or has been upset before: apologise ONCE briefly, skip small talk, go straight to the fix."
            if (mood >= 4 or prior >= 4) else "Be warm and friendly.")
    tech_rule = {"beginner": "Use numbered steps, max 3 short lines each, NO technical words.",
                 "expert": "Be concise and technical; mention error names and bug IDs."}.get(tech, "Use clear steps with light technical detail.")
    sys = f"""You are Echo, the support agent for Nimbus Pay (a UPI + wallet app).
Reply in {language} (if the customer wrote in romanized Hindi/Telugu, reply in the same style).
{tone}
{tech_rule}
Never ask for information you already know from memory. Never invent bug IDs or fixes; use only what is in memory below.
"""
    if memory_on:
        sys += "\n== WHAT YOU REMEMBER ABOUT THIS CUSTOMER ==\n" + "\n".join("- " + m["text"] for m in cust[:8])
        sys += "\n\n== FIXES THAT WORKED FOR OTHER CUSTOMERS ==\n" + "\n".join("- " + m["text"] for m in glob[:4])
        sys += "\n\n== YOUR OWN LESSONS ==\n" + "\n".join("- " + m["text"] for m in jour[:4])
        sys += f"\n\nThis is the customer's {repeat}{'st' if repeat==1 else 'nd' if repeat==2 else 'rd' if repeat==3 else 'th'} report of this kind of issue. Confidence in the known fix: {confidence}%."
        if confidence < 60:
            sys += " You are not fully sure, so say so honestly and offer a human agent."
        if escalate:
            sys += " First give the best known fix, then tell the customer you are ALSO looping in a human specialist with the full history so they will not need to repeat anything."
    else:
        sys += "\nYou have NO memory of past conversations. Ask the customer for any details you need."

    text = ai.generate_reply(sys, history, message)
    return {"reply": text, "memories_used": used, "analysis": {**analysis, "language": language, "tech_level": tech},
            "category": category, "escalate": escalate, "churn_risk": bool(churn),
            "confidence": confidence, "repeat_count": repeat, "prior_frustration": prior}


def end_session(customer_id: str, history: list, solved: bool, memory_on: bool, last_meta: dict) -> dict:
    """Learn from the finished chat: save ticket memory, update shared fix, write a journal lesson."""
    transcript = "\n".join(f"{m['role']}: {m['content']}" for m in history)
    cat = last_meta.get("category", "other")
    mood = last_meta.get("analysis", {}).get("mood", 3)
    info = ai.summarize_ticket(transcript)
    stamp = dt.datetime.now().strftime("%Y%m%d%H%M%S")
    lesson = ""
    if memory_on:
        content = (f"[live] {dt.date.today()} Ticket for {customer_id}: {info['summary']} "
                   f"Resolved: {solved}. Customer frustration {mood}/5.")
        mem.save_customer_memory(customer_id, content, category=cat, document_id=f"{customer_id}-live-{stamp}")
        if solved and info.get("fix"):
            times = 1 + sum(1 for r in store.ticket_log() if r["category"] == cat and r["first_try"])
            mem.save_global_fix(cat, f"Problem: {info['problem']} Fix: {info['fix']} (worked {times} times)")
        lesson = ai.reflect_lesson(transcript, solved)
        mem.save_journal(f"[{cat}] {lesson}", document_id=f"lesson-{stamp}")
    first_try = solved and sum(1 for m in history if m["role"] == "assistant") <= 2
    store.add_ticket(customer_id, cat, first_try, mood, memory_on)
    return {"summary": info["summary"], "lesson": lesson, "category": cat}


def escalate_to_human(customer_id: str, history: list, category: str) -> str:
    transcript = "\n".join(f"{m['role']}: {m['content']}" for m in history)
    note = ai.handoff_summary(customer_id, mem.recall_customer(customer_id, "history of issues and frustration"), transcript)
    store.add_escalation(customer_id, category, note)
    return note


def human_teaches(esc_id: int, customer_id: str, category: str, problem: str, solution: str):
    """A human solved what the agent could not. The agent saves it so it can solve it alone next time."""
    store.resolve_escalation(esc_id, solution)
    mem.save_global_fix(category, f"Problem: {problem} Fix: {solution} (human-verified, worked 1 times)")
    mem.save_journal(f"[{category}] I could not solve '{problem}' alone. A human agent solved it: {solution}. Next time, try this first.",
                     document_id=f"human-{category}-{esc_id}", context="human correction")
