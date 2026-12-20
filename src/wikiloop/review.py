"""Four independent reviewers, using the eight criteria from Table 20."""
import json
from concurrent.futures import ThreadPoolExecutor
from importlib.resources import files


RUBRICS = json.loads(files("wikiloop").joinpath("rubrics.json").read_text(encoding="utf-8"))
ROLES = {
    "content": ["Content Completeness", "Content Relevance", "Neutral"],
    "structure": ["Section Hierarchy", "Outline Coverage"],
    "credibility": ["Citation Completeness", "Source Authority"],
    "style": ["Preface Conciseness"],
}


def review(article, sources, reviewer, workers):
    titles = [s["title"] for s in article["sections"]]
    cited = {i for s in article["sections"] for c in s["claims"] for i in c["citations"]}
    evidence = [d for d in sources if d["id"] in cited]

    def assess(role):
        criteria = {k: RUBRICS[k] for k in ROLES[role]}
        scope = ["lead"] if role == "style" else titles
        result = reviewer.ask("review", "For each item in scope, rate every supplied criterion exactly once. "
                              "Use the article as context. Return {ratings: [{section: exact scope item, "
                              "criterion: exact criterion name, score: integer 1..5, reason: string, "
                              "action: retrieve|outline|polish|keep, request: string}]}. "
                              "For retrieve, request must specify missing evidence. Use keep only at score 5.",
                              role=role, criteria=criteria, scope=scope, article=article,
                              sources=evidence if role == "credibility" else [])
        ratings = result["ratings"]
        expected = {(s, k) for s in scope for k in criteria}
        for rating in ratings:
            pair = rating["section"], rating["criterion"]
            value = rating["score"]
            if pair not in expected or type(value) is not int or not 1 <= value <= 5:
                raise ValueError(f"Invalid {role} rating: {pair}")
            expected.remove(pair)
            if rating["action"] not in ("retrieve", "outline", "polish", "keep") or not rating["reason"].strip():
                raise ValueError("Invalid review action or reason")
            if rating["action"] == "keep" and value < 5:
                raise ValueError("Scores below five require actionable feedback")
            if rating["action"] != "keep" and not rating["request"].strip():
                raise ValueError("Missing revision request")
        if expected:
            raise ValueError(f"Incomplete {role} review")
        return ratings

    with ThreadPoolExecutor(workers) as pool:
        return dict(zip(ROLES, pool.map(assess, ROLES)))


def valid_feedback(model, kind, proposals, state):
    if not proposals:
        return []
    result = model.ask("validate", "Check each request against the latest state. Drop obsolete or resolved "
                       "requests. Return {valid: [{index: zero-based proposal index, section: current title, "
                       "lead or *}]}. Map renamed sections to their new titles.",
                       kind=kind, proposals=proposals, state=state)
    accepted, seen = [], set()
    titles = {s["title"] for s in state["outline"]} | {"*", "lead"}
    for item in result["valid"]:
        i = item["index"]
        if type(i) is not int or i in seen or not 0 <= i < len(proposals) or item["section"] not in titles:
            raise ValueError("Invalid feedback selection")
        seen.add(i)
        accepted.append({**proposals[i], "section": item["section"]})
    return accepted
