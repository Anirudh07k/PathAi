"""Budget-constrained prerequisite planner: exact small cases, greedy larger cases."""
from itertools import combinations
from app.services.pathway import SKILLS, ROLES, normalize_exact

# Illustrative study-hour estimates, not empirically validated.
HOURS = {s["name"]: s["hours"] for s in SKILLS}
PARENTS = {s["name"]: set(s.get("prerequisites", [])) for s in SKILLS}


def order_skills(selected, known):
    remaining = set(selected) - set(known)
    done = set(known)
    ordered = []
    while remaining:
        ready = sorted(s for s in remaining if PARENTS[s] <= done)
        if not ready:
            raise ValueError("Missing prerequisites or cyclic skill graph")
        for skill in ready:
            ordered.append(skill)
            done.add(skill)
            remaining.remove(skill)
    return ordered


def plan(required, known, budget):
    if budget < 0:
        raise ValueError("Budget must be nonnegative")
    required, known = set(required), set(known)
    if (required | known) - PARENTS.keys():
        raise ValueError("Unknown skill")
    needed = set(required - known)
    stack = list(needed)
    while stack:
        for parent in PARENTS[stack.pop()]:
            if parent not in known and parent not in needed:
                needed.add(parent)
                stack.append(parent)
    missing = sorted(needed - known)
    full_order = order_skills(missing, known)
    full_hours = sum(HOURS[s] for s in full_order)
    method = "exact"
    if full_hours <= budget:
        best = set(missing)
    elif len(missing) <= 16:
        best = set()
        best_score = (0, 0, 0)
        for size in range(1, len(missing) + 1):
            for subset in combinations(missing, size):
                selected = set(subset)
                cost = sum(HOURS[s] for s in selected)
                if cost > budget or any(not PARENTS[s] <= (known | selected) for s in selected):
                    continue
                score = (len(required & selected), len(selected), -cost)
                if score > best_score:
                    best, best_score = selected, score
    else:
        # Deterministic greedy packages: each target includes its unmet prerequisites.
        # This scales polynomially but does not guarantee a global optimum.
        method = "greedy"
        best = set()
        remaining_hours = budget
        def package(skill):
            result, pending = set(), [skill]
            while pending:
                current = pending.pop()
                if current in known or current in best or current in result:
                    continue
                result.add(current)
                pending.extend(PARENTS[current])
            return result
        while True:
            candidates = []
            for skill in sorted(required - known - best):
                bundle = package(skill)
                cost = sum(HOURS[s] for s in bundle)
                if 0 < cost <= remaining_hours:
                    gain = len(bundle & required)
                    candidates.append(((-gain / cost, -gain, cost, skill), bundle, cost))
            if not candidates:
                break
            _, bundle, cost = min(candidates, key=lambda item: item[0])
            best.update(bundle)
            remaining_hours -= cost
        # Spend remaining time on ready prerequisites or target skills.
        while True:
            ready = [s for s in missing if s not in best and PARENTS[s] <= (known | best)
                     and HOURS[s] <= remaining_hours]
            if not ready:
                break
            skill = min(ready, key=lambda s: (s not in required, HOURS[s], s))
            best.add(skill)
            remaining_hours -= HOURS[skill]
    ordered = order_skills(best, known)
    return {
        "budget_hours": budget,
        "planning_method": method,
        "estimated_full_hours": sum(HOURS[s] for s in full_order),
        "planned_hours": sum(HOURS[s] for s in ordered),
        "full_path": full_order,
        "scheduled": [{"skill": s, "hours": HOURS[s],
                       "prerequisites": sorted(PARENTS[s])} for s in ordered],
        "deferred": [s for s in full_order if s not in best],
        "target_skills_covered": sorted(required & (known | best)),
        "target_skills_total": len(required),
        "estimates_note": "Illustrative study hours; completion is not proof of mastery."
    }


def compare_roles(skills, budget):
    known, unknown = normalize_exact(skills)
    results = [{"role": role, **plan(info["skills"], known, budget)}
               for role, info in ROLES.items()]
    results.sort(key=lambda r: (r["estimated_full_hours"], r["role"]))
    return {"careers": results, "unrecognized_skills": unknown}
