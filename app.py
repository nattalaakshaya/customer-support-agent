"""Echo - a support agent that remembers every customer and learns from every ticket.
Run:  streamlit run app.py"""
import json, os
import pandas as pd
import streamlit as st

import agent, memory as mem, intelligence as ai, store

st.set_page_config(page_title="Echo | Memory-powered support", page_icon="🧠", layout="wide")
store.ensure_baseline()

SEED = json.load(open(os.path.join(os.path.dirname(__file__), "data", "seed_data.json"), encoding="utf-8"))
PEOPLE = {c["id"]: c for c in SEED["customers"]}
MOOD = {1: "😊 calm", 2: "🙂 fine", 3: "😐 neutral", 4: "😠 frustrated", 5: "🤬 very angry"}


@st.cache_resource
def boot():
    try:
        mem.ensure_banks()
        return True
    except Exception as e:
        return str(e)


status = boot()
if status is not True:
    st.error(f"Could not connect to Hindsight: {status}. Check HINDSIGHT_URL and HINDSIGHT_API_KEY in .env")
    st.stop()

# ------------------------------------------------------------------ sidebar
with st.sidebar:
    st.title("🧠 Echo")
    st.caption("Remembers you. Learns from everyone. You stay in control.")
    cid = st.selectbox("Customer", list(PEOPLE), format_func=lambda i: f"{PEOPLE[i]['name']} ({PEOPLE[i]['language']})")
    memory_on = st.toggle("Hindsight memory ON", value=True)
    p = PEOPLE[cid]
    st.markdown(f"**Device:** {p['device']}  \n**OS:** {p['os']}  \n**App:** v{p['app_version']}  \n**Plan:** {p['plan']}")
    st.caption("Tip: use Priya for the main demo (3 tickets, rising frustration).")

hist_key, meta_key = f"hist_{cid}_{memory_on}", f"meta_{cid}_{memory_on}"
st.session_state.setdefault(hist_key, [])
st.session_state.setdefault(meta_key, [])
history, metas = st.session_state[hist_key], st.session_state[meta_key]

tabs = st.tabs(["💬 Chat", "⚖️ With vs Without memory", "🔐 Memory passport", "📈 Learning curve",
                "🚨 Churn alerts", "👩‍💼 Human desk", "📊 Insights & articles"])

# ------------------------------------------------------------------ chat
with tabs[0]:
    st.subheader(f"Support chat: {p['name']}")
    for i, m in enumerate(history):
        with st.chat_message(m["role"]):
            st.write(m["content"])
            if m["role"] == "assistant" and i // 2 < len(metas):
                meta = metas[i // 2]
                a = meta["analysis"]
                st.caption(f"Mood: {MOOD[a['mood']]} · Language: {a['language']} · Tech level: {a['tech_level']} · "
                           f"Confidence: {meta['confidence']}% · Issue seen {meta['repeat_count']}x · Category: {meta['category']}")
                if meta["memories_used"]:
                    with st.expander(f"🔍 Why I said this ({len(meta['memories_used'])} memories used)"):
                        for u in meta["memories_used"]:
                            st.markdown(f"**{u['source']}**: {u['text']}")
                if meta["escalate"]:
                    st.warning("Escalated to a human specialist" + (" · ⚠️ churn risk" if meta["churn_risk"] else ""))

    msg = st.chat_input("Type the customer's message... (try: 'My app crashed again after login!')")
    if msg:
        try:
            with st.spinner("Recalling memories and thinking..."):
                out = agent.reply(cid, msg, history, memory_on)
            history += [{"role": "user", "content": msg}, {"role": "assistant", "content": out["reply"]}]
            metas.append(out)
            if out["escalate"] and not st.session_state.get(f"esc_{cid}"):
                agent.escalate_to_human(cid, history, out["category"])
                st.session_state[f"esc_{cid}"] = True
        except Exception as e:
            st.error(f"Something failed: {e}")
        st.rerun()

    if history:
        c1, c2, _ = st.columns([1, 1, 3])
        if c1.button("✅ Mark solved & learn"):
            with st.spinner("Saving what I learned..."):
                r = agent.end_session(cid, history, True, memory_on, metas[-1])
            st.success("Saved to Hindsight.")
            if r["lesson"]:
                st.info(f"📓 Agent's journal: {r['lesson']}")
            st.session_state[hist_key], st.session_state[meta_key] = [], []
            st.session_state.pop(f"esc_{cid}", None)
        if c2.button("❌ Not solved"):
            with st.spinner("Saving..."):
                agent.end_session(cid, history, False, memory_on, metas[-1])
                if not st.session_state.get(f"esc_{cid}"):
                    agent.escalate_to_human(cid, history, metas[-1]["category"])
            st.warning("Sent to the Human desk with a full summary.")
            st.session_state[hist_key], st.session_state[meta_key] = [], []

# ------------------------------------------------------------------ split screen
with tabs[1]:
    st.subheader("Same customer, same message. Left forgets. Right remembers.")
    q = st.text_input("Customer message", "App crashed again right after I entered my OTP", key="split_q")
    if st.button("Run both agents"):
        with st.spinner("Running both..."):
            a = agent.reply(cid, q, [], memory_on=False)
            b = agent.reply(cid, q, [], memory_on=True)
        L, R = st.columns(2)
        with L:
            st.markdown("### 🙈 Without memory")
            st.write(a["reply"])
            st.caption(f"Confidence {a['confidence']}%")
        with R:
            st.markdown("### 🧠 With Hindsight memory")
            st.write(b["reply"])
            st.caption(f"Confidence {b['confidence']}% · issue seen {b['repeat_count']}x · {len(b['memories_used'])} memories used")
            with st.expander("Memories used"):
                for u in b["memories_used"]:
                    st.markdown(f"**{u['source']}**: {u['text']}")

# ------------------------------------------------------------------ passport
with tabs[2]:
    st.subheader(f"Memory passport: everything Echo knows about {p['name']}")
    st.caption("The customer can review and delete any memory. Privacy by design.")
    try:
        items = mem.list_customer_memories(cid)
    except Exception as e:
        items, _ = [], st.error(f"Could not list memories: {e}")
    st.write(f"{len(items)} memories stored")
    for it in items:
        c1, c2 = st.columns([8, 1])
        c1.markdown(f"- {it['text']}")
        if it["document_id"] and c2.button("🗑️", key=f"del_{it['id']}"):
            mem.delete_document(it["document_id"])
            st.rerun()
    st.divider()
    if st.button("⚠️ Forget everything about this customer"):
        mem.forget_customer(cid)
        st.success("All memories for this customer were deleted.")
        st.rerun()

# ------------------------------------------------------------------ learning curve
with tabs[3]:
    st.subheader("Is Echo getting better? Issues solved on the first try")
    rows = store.ticket_log()
    df = pd.DataFrame(rows)
    df = df[df["memory_on"] == True].reset_index(drop=True) if len(df) else df
    if len(df) >= 5:
        df["first-try success % (rolling 10)"] = df["first_try"].astype(float).rolling(10, min_periods=3).mean() * 100
        st.line_chart(df["first-try success % (rolling 10)"])
        live = int((~df["simulated"]).sum())
        st.caption(f"{len(df) - live} simulated baseline tickets (to show the long-run trend) + {live} live tickets from this app.")
    else:
        st.info("Not enough tickets yet.")
    st.markdown("#### 📓 What the agent has taught itself")
    for j in mem.recall_journal("lessons learned", max_tokens=1200)[:8]:
        st.markdown(f"- {j['text']}")

# ------------------------------------------------------------------ churn
with tabs[4]:
    st.subheader("Customers at risk of leaving")
    risk = []
    for c in SEED["customers"]:
        ts = [t for t in SEED["tickets"] if t["customer_id"] == c["id"]]
        cats = [ai.categorize(t["title"] + " " + t["description"] + " " + t["crash_log"]) for t in ts]
        repeats = max([cats.count(x) for x in set(cats)] or [0])
        top = max([t["frustration"] for t in ts] or [0])
        esc = sum(t["escalated_to_human"] for t in ts)
        score = repeats * 2 + top + esc * 2
        level = "🔴 HIGH" if (repeats >= 2 and top >= 4) or score >= 10 else "🟠 MEDIUM" if score >= 7 else "🟢 LOW"
        risk.append({"Customer": c["name"], "Tickets": len(ts), "Repeat issue": repeats, "Peak frustration": top,
                     "Escalations": esc, "Risk": level, "_s": score})
    st.dataframe(pd.DataFrame(risk).sort_values("_s", ascending=False).drop(columns="_s"), hide_index=True, width="stretch")
    st.caption("Rule: repeated issue + high frustration (or escalations) = at risk. Suggested action: human call + goodwill credit.")

# ------------------------------------------------------------------ human desk
with tabs[5]:
    st.subheader("Human desk: teach the agent")
    esc = store.escalations()
    open_ = [e for e in esc if e["status"] == "open"]
    st.write(f"{len(open_)} open escalations")
    for e in open_:
        with st.expander(f"#{e['id']} · {PEOPLE.get(e['customer_id'], {}).get('name', e['customer_id'])} · {e['category']}"):
            st.markdown("**Auto handoff summary** (customer never repeats themselves):")
            st.write(e["summary"])
            sol = st.text_area("Your solution", key=f"sol_{e['id']}")
            if st.button("Resolve & teach Echo", key=f"res_{e['id']}") and sol.strip():
                agent.human_teaches(e["id"], e["customer_id"], e["category"], e["summary"][:150], sol.strip())
                st.success("Echo saved this fix and lesson. Next time it solves this alone.")
                st.rerun()
    done = [e for e in esc if e["status"] == "resolved"]
    if done:
        st.markdown("#### Taught so far")
        for e in done:
            st.markdown(f"- **{e['category']}**: {e['human_solution']}")

# ------------------------------------------------------------------ insights + articles
with tabs[6]:
    st.subheader("Product insights")
    if st.button("Generate insights report"):
        with st.spinner("Reading all customer memories..."):
            allmem = mem.recall_everyone("crashes, bugs, unresolved issues, frustration")
            log = store.ticket_log()
            stats = f"{len(log)} tickets logged; first-try success {sum(r['first_try'] for r in log)}/{len(log)}"
            st.markdown(ai.insights_report(allmem, stats))
    st.divider()
    st.subheader("Self-writing help articles")
    counts = {}
    for g in SEED["global_fixes"]:
        counts[ai.categorize(g["problem"])] = {"problem": g["problem"], "fix": g["fix"], "times": g["times_worked"]}
    for r in store.ticket_log():
        if not r["simulated"] and r["first_try"] and r["category"] in counts:
            counts[r["category"]]["times"] += 1
    ready = {k: v for k, v in counts.items() if v["times"] >= 3}
    st.caption("An article is drafted only when a fix has worked 3+ times.")
    for k, v in ready.items():
        with st.expander(f"{v['problem']} (worked {v['times']}x)"):
            if st.button("Draft help article", key=f"art_{k}"):
                st.markdown(ai.help_article(v["problem"], v["fix"], v["times"]))
