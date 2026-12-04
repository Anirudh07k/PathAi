import pymupdf
from fastapi.testclient import TestClient
from app import main

client = TestClient(main.app)

def test_health():
    assert client.get("/health").json() == {"status": "ok"}

def test_extract_aliases(monkeypatch):
    monkeypatch.setenv("PATHAI_DISABLE_SEMANTIC", "1")
    data = client.post("/api/extract-skills", json={"syllabus":"Python; SQL", "job_description":"Python; Pandas"}).json()
    assert data["mode"] == "alias"
    assert {s["skill"] for s in data["curriculum"]} == {"Python", "SQL"}
    assert {s["skill"] for s in data["job"]} == {"Python", "Pandas"}

def test_semantic_candidates(monkeypatch):
    monkeypatch.delenv("PATHAI_DISABLE_SEMANTIC", raising=False)
    class MockMatcher:
        def match_skills(self, text, database, threshold):
            return [{"skill":"SQL","confidence":0.8}]
    monkeypatch.setattr(main, "get_matcher", lambda: MockMatcher())
    data = client.post("/api/extract-skills", json={"syllabus":"Python", "job_description":"relational queries"}).json()
    assert data["mode"] == "hybrid"
    assert data["job"][0]["method"] == "semantic"

def test_pdf():
    with pymupdf.open() as doc:
        doc.new_page().insert_text((72,72), "Python and SQL")
        raw = doc.tobytes()
    response = client.post("/api/extract-pdf", files={"file":("syllabus.pdf",raw,"application/pdf")})
    assert response.status_code == 200
    assert "Python and SQL" in response.json()["text"]

def test_bad_pdf():
    assert client.post("/api/extract-pdf", files={"file":("bad.pdf",b"not a PDF","application/pdf")}).status_code == 400

def test_plan():
    response = client.post("/api/plan",json={"curriculum_skills":["Python"],"required_skills":["Pandas"],"known_skills":["Python"],"days":5,"hours_per_day":5})
    assert response.status_code == 200
    data = response.json()
    assert data["curriculum_gaps"] == ["Pandas"]
    assert data["personal_gaps"] == ["Pandas"]
    assert data["plan"]["planned_hours"] == 25
    assert [x["skill"] for x in data["plan"]["scheduled"]] == ["NumPy","Pandas"]
    assert len(data["careers"]) == 22

def test_invalid_budget():
    assert client.post("/api/plan",json={"required_skills":["Python"],"days":0,"hours_per_day":3}).status_code == 422

def test_catalog():
    data = client.get("/api/catalog").json()
    assert len(data["skills"]) == 81
    assert len(data["roles"]) == 22
    assert any(r["name"] == "Cybersecurity Analyst" for r in data["roles"])

def test_new_aliases(monkeypatch):
    monkeypatch.setenv("PATHAI_DISABLE_SEMANTIC", "1")
    data = client.post("/api/extract-skills",json={"syllabus":"HTML; CSS; Javascript","job_description":"ReactJS; PostgreSQL; Kubernetes; AWS"}).json()
    assert {"React","PostgreSQL","Kubernetes","AWS"} <= {s["skill"] for s in data["job"]}

def test_profile_skill_candidates(monkeypatch):
    monkeypatch.setenv("PATHAI_DISABLE_SEMANTIC", "1")
    data = client.post("/api/profile-skills",json={"text":"Python; SQL"}).json()
    assert {s["skill"] for s in data["skills"]} == {"Python","SQL"}

def test_market_sample():
    response = client.post("/api/market-insights",json={"descriptions":["Python; SQL","Python; Docker","Python; SQL"]})
    assert response.status_code == 200
    data = response.json()
    assert data["sample_size"] == 2
    counts = {s["skill"]:s["count"] for s in data["skills"]}
    assert counts == {"Python":2,"SQL":1,"Docker":1}

def test_market_empty():
    assert client.post("/api/market-insights",json={"descriptions":[" "]}).status_code == 400

def test_learning_catalog_and_plan():
    data = client.get("/api/catalog").json()
    assert all(s["learning"]["resources"][0]["url"].startswith("https://") and s["learning"]["practice"] and s["learning"]["topics"] and s["learning"]["deliverable"] for s in data["skills"])
    assert all(r["project"]["required_skills"] == r["skills"] for r in data["roles"])
    result = client.post("/api/plan",json={"required_skills":["Pandas"],"known_skills":["Python"],"days":2,"hours_per_day":5}).json()["plan"]
    assert result["scheduled"][0]["skill"] == "NumPy"
    assert result["scheduled"][0]["learning"]["resources"]
    assert result["deferred_learning"][0]["skill"] == "Pandas"
