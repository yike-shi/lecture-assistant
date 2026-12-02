# AI Lecture Assistant — technology skeleton

Streamlit web app + Supabase (PostgreSQL) database + any OpenAI-compatible AI API.

Flow: record the lecture in the browser, upload a recording, or paste text → the recording is cut into 10-minute pieces (ffmpeg) and transcribed → AI generates summary, key points, glossary and flashcards → stored in the database → user reviews notes and flips flashcards.

User tracking:
- Each user gets a unique id (kept in the URL); each visit gets a session id.
- `actions`: every click / choice (open app, change page, choose language, generate, select lecture, open/close notes, show/hide answer), with time.
- `reading_time`: one row each time a lecture's notes are opened; `last_seen_at` is refreshed every 15 s while they stay open, so the time spent is known even if the user just closes the browser.

## Files
- `app.py` — the app
- `schema.sql` — tables + example tracking queries (slide 9c)
- `requirements.txt` — Python dependencies
- `packages.txt` — system package for Streamlit Cloud (ffmpeg, to cut recordings)
- `secrets.toml.example` — settings to copy into Streamlit secrets (never commit real keys)

## Setup
1. **Supabase**: create a free project → SQL Editor → paste `schema.sql` → Run.
   Then Project Settings → API: copy the project URL and an API key.
2. **GitHub**: push these files to a repository (without any real key).
3. **Streamlit Community Cloud** (share.streamlit.io): New app → pick the repo, branch `main`, file `app.py`.
   In Advanced settings → Secrets, paste the content of `secrets.toml.example` with your real values.
4. Open the app URL. Without `AI_API_KEY`, a simple rule-based fallback is used, so the whole pipeline can be tested without AI.

## Run locally
```
pip install -r requirements.txt
mkdir -p .streamlit && cp secrets.toml.example .streamlit/secrets.toml   # then fill in values
streamlit run app.py
```
