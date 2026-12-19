"""Load the fake Nimbus Pay data into Hindsight.   Run once:  python seed.py
Retains are sent async, so give Hindsight 1-3 minutes to finish processing."""
import json, os
import memory as mem

mem.ensure_banks()
c = mem.client()
data = json.load(open(os.path.join(os.path.dirname(__file__), "data", "seed_data.json"), encoding="utf-8"))
people = {x["id"]: x for x in data["customers"]}

for x in data["customers"]:
    c.retain(bank_id=mem.CUSTOMERS, context="customer profile", tags=[mem.tag(x["id"])],
             document_id=f"{x['id']}-profile", retain_async=True,
             content=(f"{x['name']} ({x['city']}) uses a {x['device']} on {x['os']}, Nimbus Pay version {x['app_version']}, "
                      f"{x['plan']} plan. Prefers {x['language']}. Tech level: {x['tech_level']}."))
    print("profile", x["id"])

for t in data["tickets"]:
    x = people[t["customer_id"]]
    first = t["crash_log"].splitlines()[0] if t["crash_log"] else "no crash log"
    c.retain(bank_id=mem.CUSTOMERS, context="support ticket", retain_async=True,
             tags=[mem.tag(t["customer_id"]), f"severity:{t['severity']}"], document_id=f"{t['customer_id']}-{t['ticket_id']}",
             content=(f"[{t['date']}] Ticket {t['ticket_id']} for {x['name']}: {t['title']}. Customer said: \"{t['description']}\" "
                      f"Crash/log: {first}. Resolution: {t['resolution']} Resolved: {t['resolved']}. "
                      f"Customer frustration {t['frustration']}/5. Contacts needed: {t['contacts_needed']}."))
    print("ticket", t["ticket_id"])

for g in data["global_fixes"]:
    import intelligence as ai
    cat = ai.categorize(g["problem"])
    c.retain(bank_id=mem.GLOBAL, context="verified fix", retain_async=True, tags=[f"category:{cat}"],
             document_id=f"fix-{cat}", content=f"Problem: {g['problem']} Fix: {g['fix']} (worked {g['times_worked']} times)")
    print("fix", cat)

for i, h in enumerate(data["human_lessons"]):
    c.retain(bank_id=mem.JOURNAL, context="human lesson", retain_async=True, document_id=f"human-lesson-{i}",
             content=f"Lesson from {h['taught_by']}: {h['lesson']}")
print("Done. Wait 1-3 minutes, then check the Hindsight UI.")
