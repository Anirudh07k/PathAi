from app.services.optimizer import plan, compare_roles, HOURS

def test_budget_and_dependencies():
    result = plan(["Pandas"], [], 30)
    assert result["planned_hours"] <= 30
    known = set()
    for item in result["scheduled"]:
        assert set(item["prerequisites"]) <= known
        known.add(item["skill"])
    assert "Pandas" not in known

def test_full_path():
    result = plan(["Pandas"], ["Python"], 100)
    assert result["full_path"] == ["NumPy", "Pandas"]
    assert result["planned_hours"] == HOURS["NumPy"] + HOURS["Pandas"]
    assert not result["deferred"]

def test_zero_budget():
    assert plan(["Python"], [], 0)["scheduled"] == []

def test_comparison():
    result = compare_roles(["Python"], 40)
    assert len(result["careers"]) == 22
    assert all(r["planned_hours"] <= 40 for r in result["careers"])

def test_large_catalog_budget_and_prerequisites():
    from app.services.optimizer import PARENTS
    result = plan(list(PARENTS), [], 100)
    assert result["planning_method"] == "greedy"
    assert result["planned_hours"] <= 100
    known = set()
    for item in result["scheduled"]:
        assert set(item["prerequisites"]) <= known
        known.add(item["skill"])

def test_entire_catalog_is_acyclic():
    from app.services.optimizer import PARENTS, order_skills
    assert len(order_skills(PARENTS, [])) == 81
