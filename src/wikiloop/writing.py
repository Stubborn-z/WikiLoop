"""Parallel, evidence-linked section writing with stable numeric citations."""
import re
from concurrent.futures import ThreadPoolExecutor

from .planning import select_sources


def claims(rows, allowed, subheadings=()):
    if not isinstance(rows, list) or not rows:
        raise ValueError("A section or lead must contain claims")
    result = []
    for row in rows:
        text = row["text"].strip()
        ids = row["citations"]
        if not text or re.search(r"\[\d+\]", text):
            raise ValueError("Store citation numbers separately from prose")
        if not isinstance(ids, list) or not ids or any(type(i) is not int or i not in allowed for i in ids):
            raise ValueError(f"Missing or unknown citation in {text[:65]}")
        claim = {"text": text, "citations": list(dict.fromkeys(ids))}
        heading = row.get("subheading")
        if heading:
            if heading not in subheadings:
                raise ValueError("Unknown subheading")
            claim["subheading"] = heading
        result.append(claim)
    if subheadings:
        order = {h: i for i, h in enumerate(subheadings)}
        result.sort(key=lambda c: order.get(c.get("subheading"), -1))
    return result


FORMAT = ("Return {claims: [{text: string, citations: [integer source IDs]}]}. Each entry is a single "
          "supported statement. Keep citation numbers out of text. Cite only supplied IDs.")


def write_sections(topic, outline, sources, model, cfg, old=None, changed=(), feedback=()):
    prior = {s["title"]: s for s in (old or [])}
    previous_outline = list(prior.values())

    def compose(index):
        section = outline[index]
        title = section["title"]
        existing = prior.get(title)
        advice = [f["request"] for f in feedback if f["section"] in (title, "*")]
        evidence = select_sources(section, sources, cfg)
        ids = {s["id"] for s in evidence}
        if existing:
            cited = {i for c in existing["claims"] for i in c["citations"]}
            same = all(existing[k] == section[k] for k in section)
            if same and not advice and not set(changed).intersection(ids | cited):
                return existing
            evidence.extend(s for s in sources if s["id"] in cited - ids)
        baseline = existing
        if baseline is None and index < len(previous_outline):
            previous = previous_outline[index]
            if previous["title"] not in {s["title"] for s in outline}:
                baseline = previous
                old_ids = {i for c in previous["claims"] for i in c["citations"]}
                evidence.extend(s for s in sources if s["id"] in old_ids - ids)
        result = model.ask("section", "Write or revise this encyclopedia section. Address its subheadings and "
                           "the feedback using neutral, factual language. " + FORMAT +
                           " For each claim under a subheading, add a subheading field with its exact title. "
                           "Cover every subheading supported by evidence.", topic=topic, section=section,
                           outline=outline, sources=evidence, previous=baseline, feedback=advice)
        return {**section, "claims": claims(result["claims"], {s["id"] for s in evidence}, section["subheadings"])}

    with ThreadPoolExecutor(cfg["workers"]) as pool:
        sections = list(pool.map(compose, range(len(outline))))
    return sections


def finish(topic, sections, model, lead_feedback=()):
    flat = [c["text"] for s in sections for c in s["claims"]]
    duplicates = model.ask("deduplicate", "Find statements duplicating earlier facts across sections. "
                           "Return {remove: [zero-based indices of redundant statements]}. Keep unique information.",
                           statements=flat)["remove"]
    if not isinstance(duplicates, list) or any(type(i) is not int or not 0 < i < len(flat) for i in duplicates):
        raise ValueError("Invalid duplicate indices")
    index = 0
    cleaned, seen = [], set()
    for section in sections:
        keep = []
        for row in section["claims"]:
            key = row["text"].casefold().strip()
            if index not in duplicates and key not in seen:
                keep.append(row)
                seen.add(key)
            index += 1
        if keep:
            used = {c.get("subheading") for c in keep}
            cleaned.append({**section, "claims": keep,
                            "subheadings": [h for h in section["subheadings"] if h in used]})
    result = model.ask("lead", "Write a concise introduction summarizing the finished sections. "
                       "Reuse their supporting citations. " + FORMAT, topic=topic, sections=cleaned,
                       feedback=list(lead_feedback))
    cited = {i for s in cleaned for c in s["claims"] for i in c["citations"]}
    return {"title": topic, "lead": claims(result["claims"], cited), "sections": cleaned}


def markdown(article, sources, language):
    def render(group):
        return " ".join(c["text"] + " " + "".join(f"[{i}]" for i in c["citations"]) for c in group)
    lines = ["# " + article["title"], render(article["lead"])]
    for section in article["sections"]:
        lines.append("## " + section["title"])
        for heading in [None, *section["subheadings"]]:
            group = [c for c in section["claims"] if c.get("subheading") == heading]
            if group:
                if heading:
                    lines.append("### " + heading)
                lines.append(render(group))
    lines.append("## 参考文献" if language == "zh" else "## References")
    used = {i for group in [article["lead"], *[s["claims"] for s in article["sections"]]]
            for c in group for i in c["citations"]}
    for source in sources:
        if source["id"] in used:
            title = " ".join(source["title"].split())
            lines.append(f"[{source['id']}] {title} — <{source['url']}>")
    return "\n\n".join(lines) + "\n"
