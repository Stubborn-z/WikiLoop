"""Draft from the topic, ground the hierarchy in evidence, then apply revisions."""
from .retrieval import rank


def plan(topic, model, sources, previous=None, feedback=None, history=None):
    if previous is None:
        previous = model.ask("draft", "Draft an outline from the topic alone. Return {headings: [strings]}.",
                             topic=topic)["headings"]
    catalog = [{"id": d["id"], "title": d["title"], "excerpt": d["text"][:450]} for d in sources]
    result = model.ask("plan", "Refine the outline using the evidence and applicable feedback. Preserve "
                       "unchanged titles and descriptions. Return {sections: [{title: string, "
                       "subheadings: [strings], focus: string}]}. Each focus describes what its section should explain.",
                       topic=topic, previous=previous, feedback=feedback or [], conversations=history or [], sources=catalog)
    sections = result["sections"]
    if not isinstance(sections, list) or not sections:
        raise ValueError("Expected a nonempty outline")
    titles = set()
    outline = []
    for section in sections:
        title = section["title"].strip()
        focus = section["focus"].strip()
        subs = section["subheadings"]
        if not title or not focus or title.casefold() in titles or "\n" in title:
            raise ValueError("Each section needs a unique title and a focus")
        if not isinstance(subs, list) or not all(isinstance(x, str) and x.strip() and "\n" not in x for x in subs):
            raise ValueError("Invalid subheadings")
        subs = list(dict.fromkeys(x.strip() for x in subs))
        titles.add(title.casefold())
        outline.append({"title": title, "subheadings": subs, "focus": focus})
    return outline


def select_sources(section, sources, cfg):
    query = " ".join([section["title"], *section["subheadings"], section["focus"]])
    return rank(query, sources, cfg["sources_per_section"], cfg.get("encoder"))
