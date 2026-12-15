# Keyword Studio — Automated AI Keyword Research

Production-ready FastAPI + React/Tailwind keyword research application powered by the **Google Gemini API** (`google-genai` Interactions API) and pluggable verified keyword metrics providers (**DataForSEO** / **Keywords Everywhere**), with zero dependency on an active Google Ads campaign or Google Ads API access.

## Features

- **Automated Pipeline from Business Description**: Enter a business name and description—Gemini (`gemini-4-hydrogen`) automatically extracts services, expands targeted keyword candidates across search stages, classifies intent (`informational`, `commercial`, `transactional`, `navigational`), scores priority (1–100), groups into topic clusters, and generates an SEO + Paid Search strategy.
- **Pluggable Verified Metrics Providers**:
  - **DataForSEO (`dataforseo`)**: Verified monthly search volume, 12-month history, CPC bids, competition level/index, related keyword discovery, and keyword difficulty.
  - **Keywords Everywhere (`keywords_everywhere`)**: Verified search volume, CPC, competition, and 12-month trends.
  - **AI Discovery Fallback (`none`)**: Runs cleanly without a paid metrics provider—leaves search volume, CPC, and competition empty (`Unverified`) rather than inventing numbers.
- **Deterministic Verbatim Grounding**: `app/validator.py` verifies every keyword returned by the LLM exists verbatim in the source candidate pool and strictly separates verified provider metrics from AI-generated tags.
- **SQLite Persistence & Metric Caching**: Saves all research runs and caches verified provider lookups (`data/keyword_research.db`) to avoid duplicate API billing.
- **Modern Dashboard (`frontend/`)**: Built with React, Vite, and Tailwind CSS; served directly by FastAPI at `/`.

## Quickstart

```powershell
# 1. Install backend dependencies
.\venv\Scripts\pip.exe install -r requirements.txt

# 2. Configure .env (copy from .env.example)
# Set GEMINI_API_KEY and optionally DATAFORSEO_LOGIN / DATAFORSEO_PASSWORD or KEYWORDS_EVERYWHERE_API_KEY

# 3. Build frontend dashboard (already pre-built in frontend/dist)
cd frontend
npm.cmd install
npm.cmd run build
cd ..

# 4. Start the FastAPI server (serves both API and Dashboard at http://127.0.0.1:8000)
.\venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
```

## API Endpoints

- `GET /` — Keyword Studio Web Dashboard
- `GET /health` — Health & configuration check
- `GET /api/v1/providers/status` — Active Gemini & metrics provider status
- `POST /api/v1/keyword-research` — Synchronous keyword research endpoint (backwards-compatible)
- `POST /api/v1/research/jobs` & `GET /api/v1/research/jobs/{job_id}` — Async background pipeline with live stage progress
- `GET /api/v1/research/runs` & `GET /api/v1/research/runs/{run_id}` — Saved research runs
- `PATCH /api/v1/research/runs/{run_id}/keywords/{keyword_id}` — Curate selection, intent, or channel
- `GET /api/v1/research/runs/{run_id}/export?format=csv|json` — Export curated keywords

## Running Tests

```powershell
.\venv\Scripts\python.exe -m unittest discover -s tests -v
```
