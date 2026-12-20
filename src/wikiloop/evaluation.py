"""External rubric grading, reference overlap and Appendix A.3 citation checks."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from statistics import mean

from .retrieval import similarities, tokens
from .review import RUBRICS
from .writing import markdown

OUTLINE = ("Guidance for Content Generation", "Hierarchical Clarity", "Logical Coherence")
ARTICLE = ("Relevance", "Breadth", "Interest Level", "Organization")


def article_parts(article):
    headings, sentences = [], []
    if "sections" in article:
        sentences.extend(c["text"] for c in article["lead"])
        for s in article["sections"]:
            headings.extend([s["title"], *s["subheadings"]])
            sentences.extend(c["text"] for c in s["claims"])
    else:
        # The repository extractor nests section records under content.
        def visit(sections):
            for s in sections:
                headings.append(s["section_title"])
                sentences.extend(c["sentence"] for c in s["section_content"])
                visit(s.get("subsections", []))
        sentences.append(article.get("summary", ""))
        visit(article["content"])
    return headings, "\n".join(sentences)


def overlap(pred, ref):
    a, b = tokens(pred), tokens(ref)
    if not a or not b:
        raise ValueError("Expected nonempty generated and reference text")
    # LCS with a single row of memory.
    last = [0] * (len(b) + 1)
    for word in a:
        row = [0]
        for j, target in enumerate(b):
            row.append(last[j] + 1 if word == target else max(row[-1], last[j+1]))
        last = row
    return {"ROUGE-1": 2 * sum((Counter(a) & Counter(b)).values()) / (len(a) + len(b)),
            "ROUGE-L": 2 * last[-1] / (len(a) + len(b))}


def heading_soft_recall(gold, generated, encoder):
    g = list(dict.fromkeys(gold))
    p = list(dict.fromkeys(generated))
    if not g:
        return None
    if not p:
        return 0.0
    matrix = similarities(g, g + p, encoder)
    matched = [i for i, row in enumerate(matrix) if max(row[len(g):]) >= 0.7]
    def cardinality(indices):
        return sum(1 / sum(max(0, matrix[i][j]) for j in indices) for i in indices)
    return min(1.0, cardinality(matched) / cardinality(range(len(g))))


def verifiability(article, sources, entails):
    evidence = {s["id"]: s["text"] for s in sources}
    claims = article["lead"] + [c for s in article["sections"] for c in s["claims"]]
    correct = supported = total = 0
    for claim in claims:
        ids = list(dict.fromkeys(claim["citations"]))
        total += len(ids)
        passages = [evidence[i] for i in ids if i in evidence]
        if not passages or not entails(claim["text"], passages):
            continue
        supported += 1
        if len(passages) == 1:
            correct += 1
            continue
        for i, passage in enumerate(passages):
            if entails(claim["text"], [passage]) or not entails(claim["text"], passages[:i] + passages[i+1:]):
                correct += 1
    return {"citation_recall": supported / len(claims) if claims else 0.0,
            "citation_precision": correct / total if total else 0.0}


def evaluate(run, reference=None, judges=(), nli=None, encoder=None, meteor=False, workers=4):
    article = run["article"]
    headings, text = article_parts(article)
    report = {"topic": article["title"]}
    if reference is not None:
        ref_headings, ref_text = article_parts(reference.get("article", reference))
        report.update(overlap(text, ref_text))
        if encoder:
            report["heading_soft_recall"] = heading_soft_recall(ref_headings, headings, encoder)
        if meteor:
            from nltk.translate.meteor_score import meteor_score
            report["METEOR"] = meteor_score([tokens(ref_text)], tokens(text))
    if judges:
        if len({j.name for j in judges}) != len(judges):
            raise ValueError("Assign distinct model IDs to judges")
        outline = "\n".join(s["title"] + "".join("\n  - " + h for h in s["subheadings"]) for s in article["sections"])
        full_article = markdown(article, run["sources"], run.get("language", "en"))
        items = [(j, k) for j in judges for k in OUTLINE + ARTICLE]
        def grade(pair):
            j, k = pair
            item = {"topic": article["title"], "kind": "outline" if k in OUTLINE else "article",
                    "text": outline if k in OUTLINE else full_article}
            score = j.grade(item, k + ": " + RUBRICS[k])
            if type(score) is not int or not 1 <= score <= 5:
                raise ValueError(f"Invalid {k} score from {j.name}")
            return score
        ratings = {j.name: {} for j in judges}
        with ThreadPoolExecutor(workers) as pool:
            for (j, k), score in zip(items, pool.map(grade, items)):
                ratings[j.name][k] = score
        report["judges"] = ratings
        report["mean"] = {k: mean(row[k] for row in ratings.values()) for k in OUTLINE + ARTICLE}
    if nli:
        def entails(claim, passages):
            answer = nli.ask("entailment", "Is the entire claim entailed by the supplied evidence? "
                             "Return {supported: boolean}.", claim=claim, passages=passages)
            if type(answer["supported"]) is not bool:
                raise ValueError("Expected a boolean entailment decision")
            return answer["supported"]
        report.update(verifiability(article, run["sources"], entails))
    return report
