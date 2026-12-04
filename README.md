# PathAI — AI-Powered Personalized Academic and Career Pathway Recommendation System

PathAI connects a student's curriculum with industry requirements and produces a feasible learning pathway under a specified study-time budget. This is a semester-project prototype, not a hiring or employability prediction tool.

## What it does

- Each of the 81 skills has a curated learning guide: study topics, learning links, a hands-on exercise, practical application and portfolio evidence. Scheduled and deferred skills include guides in the API/JSON report.
- Each of the 22 curated career templates has a suggested portfolio project. The capstone is not included in estimated skill-study hours. External resources may change or require sign-in; links are curated, not AI-generated or individually availability-verified.

- Career goal mode: choose a career, enter existing skills or describe projects for AI-assisted matching, and generate a pathway without documents.
- Industry sample analysis: paste up to ten job descriptions, separated by a line containing three hyphens. Count supported skill mentions per distinct posting. Results are user-provided sample evidence, not live or representative labour-market data.

- Upload text-based syllabus and job-description PDFs or paste text.
- Extract candidate skills using exact aliases and the pretrained all-MiniLM-L6-v2 Sentence Transformer with cosine similarity.
- Show supporting passages and require the student to review and correct the candidates.
- Keep curriculum coverage separate from self-reported existing skills.
- Compute curriculum and personal gaps, find prerequisite-valid pathways, and compare 22 career roles.
- Use exact subset search for up to 16 missing skills; for larger plans use deterministic prerequisite-aware greedy search (not guaranteed globally optimal).
- Export a JSON report or print a PDF from the browser.
- Load a synthetic sample scenario for demonstration, or select a curated career requirement template and edit it.

## Run locally (Windows / VS Code)

Use Python 3.11 and Node.js 22.12+ (Node 22 LTS). From the project root:

```powershell
git pull origin main
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

In another terminal:

```powershell
cd frontend
npm ci
npm run dev
```

Open http://localhost:5173. API docs: http://127.0.0.1:8000/docs. Health: http://127.0.0.1:8000/health. The model downloads on the first semantic request locally; if unavailable, the UI explicitly reports alias-only mode.

## Test

```powershell
.\.venv\Scripts\python.exe -m pytest -q
cd frontend
npm ci
npm run build
```

The API regression tests mock semantic matching and exercise PDF extraction, alias extraction, planning and validation. They do not establish real model accuracy.

## Production: one Docker service

The root Dockerfile builds React and serves its compiled assets using FastAPI. It installs CPU PyTorch and downloads the model during the image build.

With Docker installed, from the repository root:

```sh
docker build -t pathai .
docker run --rm -p 8000:10000 pathai
```

Open http://localhost:8000. No second frontend server is needed.

### Deploy to Render

1. Sign into https://dashboard.render.com and connect GitHub.
2. New > Web Service > select Anirudh07k/PathAi.
3. Select branch main and runtime Docker; leave Root Directory blank and Dockerfile Path as ./Dockerfile.
4. Choose an instance with sufficient memory for PyTorch and the model (2 GB or more recommended for testing; actual memory usage must be measured). Free instances may run out of memory.
5. Leave Docker Command blank, set health check path /health, and deploy. The Docker command listens on the platform's PORT.
6. Open the assigned onrender.com URL. Check /health, load the sample scenario, extract skills (check that mode is AI + alias matching), review skills, optimize and export the report.

Render setup reference: https://render.com/docs/docker and https://render.com/docs/web-services.

No API keys or database are required. The app does not persist uploaded documents; use non-sensitive test documents. A public demo has no authentication or rate limiting and is not intended for unrestricted production traffic.

## API

- POST /api/profile-skills: extract candidate skills from a free-text student profile
- POST /api/market-insights: count skill mentions across up to 10 supplied job descriptions

- GET /api/catalog: categorized skills and curated career requirement templates

- GET /health (also /api/health)
- POST /api/extract-pdf: multipart file (10 MB, 100 pages, text-based PDF)
- POST /api/extract-skills: JSON syllabus and job_description (30,000 chars each)
- POST /api/plan: JSON confirmed curriculum_skills, required_skills, known_skills, days and hours_per_day

Legacy /analyze and unprefixed routes remain available.

## Evaluation and limitations

Use actual university syllabus excerpts and real job descriptions, with manually annotated supported skills. Report precision, recall, and F1 for alias-only and hybrid extraction, and validate that each scheduled prerequisite precedes its dependent skill and total estimated hours never exceed the budget. The estimates in optimizer.py are illustrative, not measured student learning times. The knowledge base covers 81 skills and 22 predefined career roles; unsupported skills are outside the current scope. Scanned PDFs need OCR elsewhere. Semantic similarity is not a probability or proof of mastery. The sample data in examples/demo.json is synthetic. No real student study or semantic accuracy claim is made.

## Stack

React, Vite, FastAPI, Pydantic, PyMuPDF, Sentence Transformers, scikit-learn, Python standard-library exact and greedy planning, JSON knowledge base, pytest, Docker.
