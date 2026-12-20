"""A scripted model for exercising orchestration locally, without model credentials."""
from .retrieval import Corpus

TOPIC = "Meridian Observatory"
DOCUMENTS = [
    {"title": "Meridian Observatory opening", "url": "https://example.org/opening",
     "text": "Meridian Observatory opened in 2004."},
    {"title": "Meridian Observatory instruments telescope", "url": "https://example.org/telescope",
     "text": "The observatory installed a reflecting telescope in 2006."},
    {"title": "Meridian Observatory public nights outreach", "url": "https://example.org/outreach",
     "text": "Monthly public observing nights began in 2012."},
]
CONFIG = {"perspectives": 1, "turns": 1, "results_per_query": 1, "rounds": 2,
          "threshold": 5, "workers": 2, "sources_per_section": 2}


class ExampleModel:
    def ask(self, task, instruction, **data):
        if task == "roles":
            return {"roles": ["Instruments"]}
        if task == "question":
            return {"question": "opening" if data["role"] == "Basic facts" else "instruments telescope"}
        if task == "queries":
            return {"queries": [data["question"]]}
        if task == "answer":
            return {"answer": data["sources"][0]["text"]}
        if task == "draft":
            return {"headings": ["History", "Instruments"]}
        if task == "plan":
            titles = ["Opening", "Instruments"]
            if len(data["sources"]) == 3:
                titles.append("Public nights")
            return {"sections": [{"title": h, "focus": h, "subheadings": []} for h in titles]}
        if task == "section":
            source = data["sources"][0]
            return {"claims": [{"text": source["text"], "citations": [source["id"]]}]}
        if task == "deduplicate":
            return {"remove": []}
        if task == "lead":
            return {"claims": [{"text": "Meridian Observatory is an observatory with a reflecting telescope.",
                                "citations": [1, 2]}]}
        if task == "review":
            pending = len(data["article"]["sections"]) == 2
            ratings = []
            for section in data["scope"]:
                for criterion in data["criteria"]:
                    action, request = "keep", ""
                    if pending and section == "Opening":
                        if criterion == "Content Completeness":
                            action, request = "retrieve", "outreach public nights"
                        if criterion == "Outline Coverage":
                            action, request = "outline", "Add a section on public observing."
                    ratings.append({"section": section, "criterion": criterion, "score": 4 if request else 5,
                                    "action": action, "request": request, "reason": request or "Fixture passes."})
            return {"ratings": ratings}
        if task == "validate":
            return {"valid": []}
        raise ValueError(task)


def demo():
    from .coordinator import generate
    model = ExampleModel()
    result = generate(TOPIC, CONFIG, model, model, Corpus(DOCUMENTS))
    result["mode"] = "scripted fictional example"
    return result
