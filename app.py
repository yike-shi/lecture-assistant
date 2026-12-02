"""AI Lecture Assistant - technology skeleton (Streamlit + Supabase + AI API).

Flow: paste a lecture transcript -> AI generates notes, glossary and flashcards
-> everything is stored in Supabase -> user reviews notes and flips flashcards.

User tracking:
- every click / choice is logged in the `actions` table (with a session id per visit)
- time spent on each lecture is measured in the `reading_time` table
  (row created when notes are opened, refreshed every 15 s while they stay open)
"""
import json
import os
import re
import subprocess
import tempfile
import uuid
from datetime import datetime, timezone

import requests
import streamlit as st
from supabase import create_client

st.set_page_config(page_title="AI Lecture Assistant", page_icon="📚")
HEARTBEAT_SECONDS = 15


# ---------- Database ----------
@st.cache_resource
def get_db():
    return create_client(st.secrets["SUPABASE_URL"], st.secrets["SUPABASE_KEY"])


db = get_db()


def now():
    return datetime.now(timezone.utc).isoformat()


def log(action_type, target_id=None, details=None):
    db.table("actions").insert({
        "user_id": st.session_state.user_id,
        "session_id": st.session_state.session_id,
        "action_type": action_type,
        "target_id": target_id,
        "details": details,
    }).execute()


# ---------- Unique identifier + visit ----------
# User id is kept in the URL (?uid=...): bookmarking the page keeps the same id.
# Session id changes at each visit (new browser session).
if "user_id" not in st.session_state:
    uid = st.query_params.get("uid") or str(uuid.uuid4())
    st.query_params["uid"] = uid
    st.session_state.user_id = uid
    st.session_state.session_id = str(uuid.uuid4())
    db.table("users").upsert({"user_id": uid}).execute()
    log("open_app")


# ---------- Reading time ----------
def start_reading(lecture_id):
    row = db.table("reading_time").insert({
        "user_id": st.session_state.user_id,
        "session_id": st.session_state.session_id,
        "lecture_id": lecture_id,
    }).execute().data[0]
    st.session_state.reading_id = row["reading_id"]
    st.session_state.reading_start = datetime.now(timezone.utc)
    st.session_state.reading_lecture = lecture_id
    log("open_notes", lecture_id)


def stop_reading(reason):
    """Close the current reading (if any) and log its duration."""
    rid = st.session_state.get("reading_id")
    if rid is None:
        return
    db.table("reading_time").update({"last_seen_at": now()}).eq("reading_id", rid).execute()
    seconds = int((datetime.now(timezone.utc) - st.session_state.reading_start).total_seconds())
    log("close_notes", st.session_state.reading_lecture, f"{reason}; {seconds}s")
    st.session_state.reading_id = None
    st.session_state.reading_lecture = None


@st.fragment(run_every=HEARTBEAT_SECONDS)
def heartbeat():
    """While notes are open, refresh last_seen_at every few seconds."""
    rid = st.session_state.get("reading_id")
    if rid is not None:
        db.table("reading_time").update({"last_seen_at": now()}).eq("reading_id", rid).execute()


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


# ---------- Speech-to-text (transcription) ----------
SEGMENT_SECONDS = 600  # cut long lectures into 10-minute pieces


def split_audio(audio_bytes, filename):
    """Convert any audio to small mono MP3 pieces (needs ffmpeg).
    Returns (list of mp3 bytes, total duration in seconds)."""
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, "input" + (os.path.splitext(filename)[1] or ".wav"))
        with open(src, "wb") as f:
            f.write(audio_bytes)
        duration = float(subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", src],
            capture_output=True, text=True, check=True).stdout.strip() or 0)
        subprocess.run(
            ["ffmpeg", "-y", "-loglevel", "error", "-i", src, "-ac", "1", "-ar", "16000",
             "-b:a", "32k", "-f", "segment", "-segment_time", str(SEGMENT_SECONDS),
             os.path.join(tmp, "part%03d.mp3")],
            check=True)
        parts = sorted(p for p in os.listdir(tmp) if p.startswith("part"))
        chunks = []
        for p in parts:
            with open(os.path.join(tmp, p), "rb") as f:
                chunks.append(f.read())
        return chunks, duration


def transcribe(audio_bytes, filename):
    """OpenAI-compatible /audio/transcriptions API, one call per 10-minute piece."""
    chunks, duration = split_audio(audio_bytes, filename)
    if not st.secrets.get("AI_API_KEY"):
        return f"[No AI key: transcription skipped. Audio of {duration / 60:.1f} min received " \
               f"in {len(chunks)} piece(s).]", duration
    texts = []
    progress = st.progress(0.0, text="Transcribing...")
    for i, chunk in enumerate(chunks):
        resp = requests.post(
            st.secrets["AI_BASE_URL"].rstrip("/") + "/audio/transcriptions",
            headers={"Authorization": f"Bearer {st.secrets['AI_API_KEY']}"},
            files={"file": (f"part{i:03d}.mp3", chunk, "audio/mpeg")},
            data={"model": st.secrets["STT_MODEL"]},
            timeout=600,
        )
        resp.raise_for_status()
        texts.append(resp.json()["text"])
        progress.progress((i + 1) / len(chunks), text=f"Transcribing... {i + 1}/{len(chunks)}")
    return " ".join(texts), duration


# ---------- Widget callbacks (each one logs a click) ----------
def on_navigate():
    stop_reading("left page")
    log("navigate", details=st.session_state.page)


def on_language():
    log("choose_language", details=st.session_state.lang)


def on_source():
    log("choose_source", details=st.session_state.source)


def on_select_lecture():
    stop_reading("switched lecture")
    log("select_lecture", st.session_state.selected_lecture)


# ---------- Pages ----------
st.title("📚 AI Lecture Assistant")
st.caption(f"Your id: `{st.session_state.user_id}` — bookmark this page to keep your notes.")

page = st.radio("Page", ["New lecture", "My lectures"], horizontal=True,
                key="page", on_change=on_navigate, label_visibility="collapsed")

if page == "New lecture":
    course = st.text_input("Course name")
    lang = st.selectbox("Translate terms into",
                        ["English", "French", "Chinese", "Arabic", "Spanish"],
                        key="lang", on_change=on_language)
    source = st.radio("Lecture source",
                      ["Record in the browser", "Upload a recording", "Paste text"],
                      horizontal=True, key="source", on_change=on_source)
    audio, text = None, ""
    if source == "Record in the browser":
        st.caption("Keep this page open while recording. For a full lecture, "
                   "recording with your phone's voice recorder and uploading the file is safer.")
        audio = st.audio_input("Record the lecture")
    elif source == "Upload a recording":
        audio = st.file_uploader("Audio file",
                                 type=["mp3", "m4a", "wav", "webm", "ogg", "aac", "mp4"])
    else:
        text = st.text_area("Paste the lecture transcript (or slide text)", height=250)

    if st.button("Generate notes", type="primary", disabled=not (course and (audio or text))):
        if audio:
            log("submit_audio", details=f"{source}; {audio.size} bytes")
            try:
                with st.spinner("Transcribing the recording..."):
                    text, duration = transcribe(audio.getvalue(), audio.name or "recording.wav")
                log("transcribed", details=f"{duration:.0f}s audio; {len(text)} chars")
            except Exception as e:
                log("transcription_error", details=str(e)[:200])
                st.error(f"Transcription failed: {e}")
                st.stop()
        with st.spinner("Generating notes..."):
            try:
                out = generate(text, lang)
            except Exception as e:
                log("generation_error", details=str(e)[:200])
                st.error(f"AI generation failed: {e}")
                st.stop()
            lec = db.table("lectures").insert({
                "user_id": st.session_state.user_id,
                "course_name": course,
                "transcript": text,
            }).execute().data[0]
            db.table("notes").insert({
                "lecture_id": lec["lecture_id"],
                "summary": out["summary"],
                "key_points": "\n".join(out["key_points"]),
                "glossary": "\n".join(f"{g['term']}: {g['translation']}" for g in out["glossary"]),
            }).execute()
            db.table("flashcards").insert(
                [{"lecture_id": lec["lecture_id"], **c} for c in out["flashcards"]]
            ).execute()
            log("upload_lecture", lec["lecture_id"], f"{len(text)} chars; {lang}")
        st.success("Done! Go to 'My lectures'.")

else:
    lectures = (db.table("lectures").select("lecture_id, course_name, lecture_date")
                .eq("user_id", st.session_state.user_id)
                .order("lecture_id", desc=True).execute().data)
    if not lectures:
        st.info("No lecture yet.")
        st.stop()

    labels = {l["lecture_id"]: f"{l['course_name']} — {l['lecture_date']}" for l in lectures}
    lid = st.selectbox("Choose a lecture", list(labels), format_func=labels.get,
                       key="selected_lecture", on_change=on_select_lecture)

    if st.session_state.get("reading_lecture") != lid:
        if st.button("Open notes", type="primary"):
            start_reading(lid)
            st.rerun()
    else:
        if st.button("Close notes"):
            stop_reading("closed")
            st.rerun()

        heartbeat()
        note = db.table("notes").select("*").eq("lecture_id", lid).execute().data[0]
        st.markdown("**Summary**\n\n" + note["summary"])
        st.markdown("**Key points**" + "".join(f"\n- {p}" for p in note["key_points"].splitlines()))
        st.markdown("**Glossary**" + "".join(f"\n- {g}" for g in note["glossary"].splitlines()))

        if st.button("Hide full transcript" if st.session_state.get(f"tr{lid}") else "Show full transcript",
                     key=f"trbtn{lid}"):
            st.session_state[f"tr{lid}"] = not st.session_state.get(f"tr{lid}", False)
            log("show_transcript" if st.session_state[f"tr{lid}"] else "hide_transcript", lid)
            st.rerun()
        if st.session_state.get(f"tr{lid}"):
            tr = db.table("lectures").select("transcript").eq("lecture_id", lid).execute().data[0]
            st.text_area("Transcript", tr["transcript"], height=250, disabled=True)

        st.markdown("**Flashcards**")
        cards = db.table("flashcards").select("*").eq("lecture_id", lid).execute().data
        for c in cards:
            st.write("❓ " + c["question"])
            shown = st.session_state.get(f"ans{c['card_id']}", False)
            if st.button("Hide answer" if shown else "Show answer", key=f"card{c['card_id']}"):
                st.session_state[f"ans{c['card_id']}"] = not shown
                log("hide_answer" if shown else "show_answer", c["card_id"])
                st.rerun()
            if shown:
                st.write("✅ " + c["answer"])
