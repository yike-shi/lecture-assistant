"""AI Lecture Assistant - technology skeleton (Streamlit + Supabase + AI API).

Flow: paste a lecture transcript -> AI generates notes, glossary and flashcards
-> everything is stored in Supabase -> user reviews notes and flips flashcards.
Every user action is logged in the `actions` tracking table.
"""
import json
import re
import uuid

import requests
import streamlit as st
from supabase import create_client

st.set_page_config(page_title="AI Lecture Assistant", page_icon="📚")


# ---------- Database ----------
@st.cache_resource
def get_db():
    return create_client(st.secrets["SUPABASE_URL"], st.secrets["SUPABASE_KEY"])


db = get_db()


def log_action(user_id, action_type, target_id=None):
    db.table("actions").insert(
        {"user_id": user_id, "action_type": action_type, "target_id": target_id}
    ).execute()


# ---------- Unique identifier ----------
# The id is kept in the URL (?uid=...), so a user who bookmarks the link keeps it.
def get_user_id():
    uid = st.query_params.get("uid")
    if not uid:
        uid = str(uuid.uuid4())
        st.query_params["uid"] = uid
    if "registered" not in st.session_state:
        db.table("users").upsert({"user_id": uid}).execute()
        log_action(uid, "open_app")
        st.session_state.registered = True
    return uid


# ---------- AI ----------
PROMPT = """You help international students review university lectures.
From the lecture transcript below, return ONLY a JSON object with:
- "summary": 3-5 short sentences, in English
- "key_points": list of 3-8 short key points
- "glossary": list of {{"term": ..., "translation": ...}} for difficult technical terms (translate into {lang})
- "flashcards": list of 5 {{"question": ..., "answer": ...}}

Transcript:
{text}"""


def call_ai(text, lang):
    """OpenAI-compatible chat completions API (works with several providers)."""
    resp = requests.post(
        st.secrets["AI_BASE_URL"].rstrip("/") + "/chat/completions",
        headers={"Authorization": f"Bearer {st.secrets['AI_API_KEY']}"},
        json={
            "model": st.secrets["AI_MODEL"],
            "messages": [{"role": "user", "content": PROMPT.format(text=text, lang=lang)}],
        },
        timeout=120,
    )
    resp.raise_for_status()
    content = resp.json()["choices"][0]["message"]["content"]
    match = re.search(r"\{.*\}", content, re.S)  # strip text around the JSON
    return json.loads(match.group(0))


def fake_ai(text, lang):
    """Fallback without API key: very simple rules, just to test the pipeline."""
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]
    return {
        "summary": " ".join(sentences[:3]),
        "key_points": sentences[:5],
        "glossary": [{"term": w, "translation": "(to translate)"}
                     for w in sorted({w.lower() for w in re.findall(r"[A-Za-z]{10,}", text)})[:5]],
        "flashcards": [{"question": f"Complete: {s[: len(s) // 2]}...", "answer": s}
                       for s in sentences[:5]],
    }


def generate(text, lang):
    if st.secrets.get("AI_API_KEY"):
        return call_ai(text, lang)
    return fake_ai(text, lang)


# ---------- Pages ----------
user_id = get_user_id()
st.title("📚 AI Lecture Assistant")
st.caption(f"Your id: `{user_id}` — bookmark this page to keep your notes.")

tab_new, tab_review = st.tabs(["New lecture", "My lectures"])

with tab_new:
    course = st.text_input("Course name")
    lang = st.selectbox("Translate terms into", ["Chinese", "French", "English", "Arabic", "Spanish"])
    text = st.text_area("Paste the lecture transcript (or slide text)", height=250)
    if st.button("Generate notes", type="primary", disabled=not (course and text)):
        with st.spinner("Generating..."):
            try:
                out = generate(text, lang)
            except Exception as e:
                st.error(f"AI generation failed: {e}")
                st.stop()
            lec = db.table("lectures").insert(
                {"user_id": user_id, "course_name": course, "transcript": text}
            ).execute().data[0]
            db.table("notes").insert({
                "lecture_id": lec["lecture_id"],
                "summary": out["summary"],
                "key_points": "\n".join(out["key_points"]),
                "glossary": "\n".join(f"{g['term']}: {g['translation']}" for g in out["glossary"]),
            }).execute()
            db.table("flashcards").insert(
                [{"lecture_id": lec["lecture_id"], **c} for c in out["flashcards"]]
            ).execute()
            log_action(user_id, "upload_lecture", lec["lecture_id"])
        st.success("Done! Open the 'My lectures' tab.")

with tab_review:
    lectures = (db.table("lectures").select("lecture_id, course_name, lecture_date")
                .eq("user_id", user_id).order("lecture_id", desc=True).execute().data)
    if not lectures:
        st.info("No lecture yet.")
    for lec in lectures:
        with st.expander(f"{lec['course_name']} — {lec['lecture_date']}"):
            lid = lec["lecture_id"]
            if st.button("Show notes", key=f"notes{lid}"):
                log_action(user_id, "view_notes", lid)
                st.session_state[f"open{lid}"] = True
            if st.session_state.get(f"open{lid}"):
                note = db.table("notes").select("*").eq("lecture_id", lid).execute().data[0]
                st.markdown("**Summary**\n\n" + note["summary"])
                st.markdown("**Key points**\n" + "".join(f"\n- {p}" for p in note["key_points"].splitlines()))
                st.markdown("**Glossary**\n" + "".join(f"\n- {g}" for g in note["glossary"].splitlines()))
                st.markdown("**Flashcards**")
                cards = db.table("flashcards").select("*").eq("lecture_id", lid).execute().data
                for c in cards:
                    st.write("❓ " + c["question"])
                    if st.button("Show answer", key=f"card{c['card_id']}"):
                        log_action(user_id, "flip_card", c["card_id"])
                        st.session_state[f"ans{c['card_id']}"] = True
                    if st.session_state.get(f"ans{c['card_id']}"):
                        st.write("✅ " + c["answer"])
