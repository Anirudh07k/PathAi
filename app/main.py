from fastapi import FastAPI, HTTPException, UploadFile, File
from functools import lru_cache
import re
from pydantic import BaseModel, Field

from app.services.pathway import analyze
from pathlib import Path
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from threading import Lock
import logging
import os

DIST = Path(__file__).resolve().parents[1] / 'frontend' / 'dist'
MODEL_LOCK = Lock()
logger = logging.getLogger(__name__)

app = FastAPI(
    title="PathAI",
    description="AI-powered academic and career pathway assistant",
    version="1.0.0",
)

# Load the model only when semantic matching is requested.
@lru_cache(maxsize=1)
def get_matcher():
    from app.services.semantic_matcher import SemanticSkillMatcher
    return SemanticSkillMatcher()


class StudentProfile(BaseModel):
    subjects: list[str] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)
    profile_text: str = ""
    target_role: str


from app.services.pathway import SKILLS, ROLES

SKILL_DATABASE = {s["name"]: s["description"] for s in SKILLS}


@app.get("/api/catalog")
@app.get("/catalog")
def catalog():
    return {"skills": [{"name": s["name"], "category": s["category"], "hours": s["hours"], "description": s["description"], "learning": s["learning"]} for s in SKILLS],
            "roles": [{"name": name, "skills": info["skills"], "project": info["project"]} for name, info in ROLES.items()]}


@app.get("/")
def root():
    if (DIST / "index.html").is_file():
        return FileResponse(DIST / "index.html")
    return {
        "message": "PathAI AI engine is running",
        "version": "1.0.0",
    }


@app.get("/api/health")
@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/analyze")
def analyze_student(profile: StudentProfile):
    detected_skills = list(profile.skills)
    semantic_results = []

    if profile.profile_text.strip():
        semantic_results = get_matcher().match_skills(
            profile.profile_text,
            SKILL_DATABASE,
            threshold=0.45,
        )
        for result in semantic_results:
            if result["skill"] not in detected_skills:
                detected_skills.append(result["skill"])

    pathway_result = analyze(
        student_subjects=profile.subjects,
        student_skills=detected_skills,
        target_role=profile.target_role,
    )

    return {
        "target_role": profile.target_role,
        "input_skills": profile.skills,
        "ai_detected_skills": detected_skills,
        "semantic_matches": semantic_results,
        "pathway_analysis": pathway_result,
    }


from app.services.optimizer import plan, compare_roles
from app.services.pathway import ALIASES, normalize_exact, ROLES


def extract_skills(text):
    evidence = {}
    for line in re.split(r"[\n;]+", text):
        line = line.strip()
        if not line:
            continue
        for alias, skill in ALIASES.items():
            if re.search(r"(?<!\w)" + re.escape(alias) + r"(?!\w)", line, re.I):
                evidence.setdefault(skill, {"skill": skill, "method": "alias", "evidence": line[:300]})
    return evidence


def semantic_suggestions(text, evidence):
    # Preserve exact matches and treat semantic matches as review candidates.
    for chunk in re.findall(r"[^\n;.!?]+", text):
        for start in range(0, len(chunk), 500):
            passage = chunk[start:start+500].strip()
            if not passage:
                continue
            for match in get_matcher().match_skills(passage, SKILL_DATABASE, threshold=0.55):
                current = evidence.get(match["skill"])
                if current is None or (current["method"] == "semantic" and match["confidence"] > current["confidence"]):
                    evidence[match["skill"]] = {**match, "method": "semantic", "evidence": passage}


@app.post("/api/extract-pdf")
@app.post("/extract-pdf")
async def extract_pdf(file: UploadFile = File(...)):
    import pymupdf
    raw = await file.read(10 * 1024 * 1024 + 1)
    if len(raw) > 10 * 1024 * 1024:
        raise HTTPException(413, "PDF must be at most 10 MB")
    try:
        with pymupdf.open(stream=raw, filetype="pdf") as doc:
            if len(doc) > 100:
                raise HTTPException(400, "PDF must have at most 100 pages")
            text = "\n".join(page.get_text() for page in doc)
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(400, "Cannot read PDF")
    if not text.strip():
        raise HTTPException(400, "No extractable text; scanned PDFs are not supported")
    return {"text": text[:30000], "truncated": len(text) > 30000}


class Documents(BaseModel):
    syllabus: str = Field(max_length=30000)
    job_description: str = Field(max_length=30000)


@app.post("/api/extract-skills")
@app.post("/extract-skills")
def extract_documents(data: Documents):
    curriculum = extract_skills(data.syllabus)
    job = extract_skills(data.job_description)
    mode = "alias"
    warning = None
    if os.getenv("PATHAI_DISABLE_SEMANTIC") == "1":
        warning = "Semantic matching is disabled; exact aliases only."
    else:
        try:
            with MODEL_LOCK:
                # Use temporary copies so fallback never mixes partial results.
                a, b = dict(curriculum), dict(job)
                semantic_suggestions(data.syllabus, a)
                semantic_suggestions(data.job_description, b)
                curriculum, job = a, b
            mode = "hybrid"
        except Exception:
            logger.exception("Semantic model unavailable")
            warning = "AI model unavailable; exact aliases only. Review manually."
    return {"curriculum": sorted(curriculum.values(), key=lambda x: x["skill"]),
            "job": sorted(job.values(), key=lambda x: x["skill"]),
            "mode": mode, "warning": warning}


class PlanningRequest(BaseModel):
    curriculum_skills: list[str] = Field(default_factory=list)
    required_skills: list[str] = Field(min_length=1)
    known_skills: list[str] = Field(default_factory=list)
    days: int = Field(ge=1, le=365)
    hours_per_day: float = Field(gt=0, le=24)


@app.post("/api/plan")
@app.post("/plan")
def generate_plan(data: PlanningRequest):
    curriculum, a = normalize_exact(data.curriculum_skills)
    required, b = normalize_exact(data.required_skills)
    known, c = normalize_exact(data.known_skills)
    if a or b or c or not required:
        raise HTTPException(400, "Confirm recognized skills before planning")
    budget = data.days * data.hours_per_day
    pathway = plan(required, known, budget)
    learning = {s["name"]: s["learning"] for s in SKILLS}
    pathway["scheduled"] = [{**step, "learning": learning[step["skill"]]} for step in pathway["scheduled"]]
    pathway["deferred_learning"] = [{"skill": skill, "learning": learning[skill]} for skill in pathway["deferred"]]
    return {"curriculum_gaps": sorted(set(required) - set(curriculum)),
            "personal_gaps": sorted(set(required) - set(known)),
            "plan": pathway,
            **compare_roles(known, budget)}


class ProfileSkillsRequest(BaseModel):
    text: str = Field(min_length=1, max_length=5000)


@app.post("/api/profile-skills")
@app.post("/profile-skills")
def profile_skills(data: ProfileSkillsRequest):
    result = extract_documents(Documents(syllabus=data.text, job_description=""))
    return {"skills": result["curriculum"], "mode": result["mode"], "warning": result["warning"]}


class MarketSample(BaseModel):
    descriptions: list[str] = Field(min_length=1, max_length=10)


@app.post("/api/market-insights")
@app.post("/market-insights")
def market_insights(data: MarketSample):
    from collections import Counter
    from datetime import datetime, timezone
    samples = list(dict.fromkeys(" ".join(text.split()) for text in data.descriptions if text.strip()))
    if not samples or any(len(text) > 10000 for text in samples):
        raise HTTPException(400, "Provide 1–10 nonempty descriptions, at most 10,000 characters each.")
    counts = Counter()
    for text in samples:
        counts.update(extract_skills(text).keys())
    return {"sample_size": len(samples), "analyzed_at": datetime.now(timezone.utc).isoformat(),
            "source": "user-provided job descriptions; dates and authenticity not independently verified",
            "skills": [{"skill": name, "count": count, "percent": round(100 * count / len(samples))}
                       for name, count in sorted(counts.items(), key=lambda pair: (-pair[1], pair[0]))]}


# Serve the production Vite build from the same origin as the API.
if (DIST / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")
