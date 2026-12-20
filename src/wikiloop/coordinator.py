"""Algorithm 1: retrieval precedes outline changes, which precede local edits."""
from .planning import plan
from .retrieval import lookup, merge, retrieve
from .review import review, valid_feedback
from .writing import finish, write_sections


def outline_of(article):
    return [{k: s[k] for k in ("title", "subheadings", "focus")} for s in article["sections"]]


def generate(topic, cfg, writer, reviewer, search):
    if not topic.strip():
        raise ValueError("A topic is required")
    for k in ("perspectives", "turns", "results_per_query", "workers", "sources_per_section"):
        if type(cfg[k]) is not int or cfg[k] < 1:
            raise ValueError(f"{k} must be a positive integer")
    if type(cfg["rounds"]) is not int or cfg["rounds"] < 0 or not 1 <= cfg["threshold"] <= 5:
        raise ValueError("Invalid round limit or threshold")
    sources, history = retrieve(topic, writer, search, cfg)
    outline = plan(topic, writer, sources, history=history)
    article = finish(topic, write_sections(topic, outline, sources, writer, cfg), writer)
    initial, trace = article, []
    stop = "round_limit"
    for step in range(cfg["rounds"]):
        reviews = review(article, sources, reviewer, cfg["workers"])
        all_ratings = [r for group in reviews.values() for r in group]
        minimum = min(r["score"] for r in all_ratings)
        actions = []
        record = {"round": step + 1, "reviews": reviews, "minimum": minimum, "actions": actions}
        trace.append(record)
        if minimum >= cfg["threshold"]:
            stop = "quality_threshold"
            break
        requests = {kind: [r for r in all_ratings if r["action"] == kind]
                    for kind in ("retrieve", "outline", "polish")}
        prior = outline_of(article)
        outline = prior
        changed = set()
        for question in dict.fromkeys(f["request"] for f in requests["retrieve"]):
            changed.update(merge(sources, lookup(topic, question, writer, search, cfg)))
        if requests["retrieve"]:
            actions.append("retrieve")
            record["updated_source_ids"] = sorted(changed)
        if changed:
            outline = plan(topic, writer, sources, prior, requests["retrieve"])
            actions.append("adapt_outline")
        state = {"outline": outline, "article": article, "new_evidence": [s for s in sources if s["id"] in changed]}
        valid = valid_feedback(reviewer, "outline", requests["outline"], state)
        record["valid_outline"] = valid
        if valid:
            outline = plan(topic, writer, sources, outline, valid)
            actions.append("revise_outline")
        if changed or outline != prior:
            targeted = requests["retrieve"] if changed else []
            sections = write_sections(topic, outline, sources, writer, cfg, article["sections"], changed, targeted)
            article = finish(topic, sections, writer)
            actions.append("rewrite")
        state.update(outline=outline_of(article), article=article)
        polish = valid_feedback(reviewer, "polish", requests["polish"], state)
        record["valid_polish"] = polish
        if polish:
            sections = write_sections(topic, outline_of(article), sources, writer, cfg,
                                      article["sections"], feedback=polish)
            article = finish(topic, sections, writer, [f["request"] for f in polish if f["section"] in ("lead", "*")])
            actions.append("polish")
        record["article"] = article
        if not changed and not valid and not polish:
            stop = "no_applicable_feedback"
            break
    return {"topic": topic, "initial": initial, "article": article, "sources": sources,
            "conversations": history, "rounds": trace, "stop": stop}
