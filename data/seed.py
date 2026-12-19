"""Load the fake Nimbus Pay support data into Hindsight.
Run once:  python seed.py
Needs .env with HINDSIGHT_URL (and the API key, set up as shown in the Hindsight Cloud quickstart)."""
import json, os
from dotenv import load_dotenv
from hindsight_client import Hindsight

load_dotenv()
# NOTE: for Hindsight Cloud, pass the API key exactly as the Cloud quickstart shows.
client = Hindsight(
    base_url=os.getenv("HINDSIGHT_URL"),
    api_key=os.getenv("HINDSIGHT_API_KEY")
)

data = json.load(open(os.path.join(os.path.dirname(__file__), "seed_data.json"), encoding="utf-8"))
people = {c["id"]: c for c in data["customers"]}

# 1) Customer profiles
for c in data["customers"]:
    client.retain(
        bank_id="customers",
        content=(f"{c['name']} ({c['city']}) uses a {c['device']} on {c['os']}, Nimbus Pay version {c['app_version']}, "
                 f"{c['plan']} plan. Prefers {c['language']}. Tech level: {c['tech_level']}."),
        context="customer profile",
        tags=[f"customer:{c['id']}"],
    )

# 2) Tickets (one memory per ticket, with the crash log summary)
for t in data["tickets"]:
    c = people[t["customer_id"]]
    log_line = t["crash_log"].splitlines()[0] if t["crash_log"] else "no crash log"
    content = (f"[{t['date']}] Ticket {t['ticket_id']} for {c['name']}: {t['title']}. "
               f"Customer said: \"{t['description']}\" Crash/log: {log_line}. "
               f"Resolution: {t['resolution']} Resolved: {t['resolved']}. "
               f"Customer frustration {t['frustration']}/5. Contacts needed: {t['contacts_needed']}.")
    client.retain(bank_id="customers", content=content, context="support ticket",
                  tags=[f"customer:{t['customer_id']}", f"severity:{t['severity']}"])

# 3) Fixes that worked across customers
for g in data["global_fixes"]:
    client.retain(bank_id="global_fixes",
                  content=f"Problem: {g['problem']} Fix: {g['fix']} (worked {g['times_worked']} times)",
                  context="verified fix")

# 4) Lessons taught by human agents
for h in data["human_lessons"]:
    client.retain(bank_id="agent_journal",
                  content=f"Lesson from {h['taught_by']}: {h['lesson']}", context="human lesson")

print("Seeded:", len(data["customers"]), "customers,", len(data["tickets"]), "tickets")
