# AI Lecture Assistant — technology skeleton

Streamlit web app + Supabase (PostgreSQL) database + any OpenAI-compatible AI API.

Flow: paste a lecture transcript → AI generates summary, key points, glossary and flashcards → stored in the database → user reviews notes and flips flashcards. Each user gets a unique id (kept in the URL), and every action is logged in the `actions` tracking table.

## Files
- `app.py` — the app
- `schema.sql` — tables + example tracking queries (slide 9c)
- `requirements.txt` — Python dependencies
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
