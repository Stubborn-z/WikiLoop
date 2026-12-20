"""Perspective conversations and URL-stable evidence retrieval."""
import ipaddress
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from math import sqrt
from threading import Lock
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from .client import credential, post


def tokens(text):
    return re.findall(r"[\u3400-\u9fff]|[^\W_\u3400-\u9fff]+", text.casefold())


def canonical(url):
    parsed = urlsplit(url)
    domain = (parsed.hostname or "").lower().rstrip(".")
    if parsed.scheme not in ("https", "http") or "." not in domain or parsed.username or parsed.password:
        return None
    try:
        if not ipaddress.ip_address(domain).is_global:
            return None
    except ValueError:
        pass
    if any(domain == suffix or domain.endswith("." + suffix) for suffix in
           ("wikipedia.org", "reddit.com", "facebook.com", "quora.com", "tiktok.com", "localhost", "local")):
        return None
    query = [(k, v) for k, v in parse_qsl(parsed.query) if not k.lower().startswith("utm_")]
    return urlunsplit((parsed.scheme, parsed.netloc.lower(), parsed.path.rstrip("/"), urlencode(query), ""))


_encoder_lock = Lock()


@lru_cache(maxsize=1)
def encoder(name):
    from sentence_transformers import SentenceTransformer
    return SentenceTransformer(name)


def similarities(queries, passages, model=None):
    if model:
        with _encoder_lock:
            vectors = encoder(model).encode(queries + passages, normalize_embeddings=True)
        return (vectors[:len(queries)] @ vectors[len(queries):].T).tolist()
    counts = [Counter(tokens(x)) for x in queries + passages]
    def cosine(a, b):
        norm = sqrt(sum(v*v for v in a.values()) * sum(v*v for v in b.values()))
        return sum(v * b[k] for k, v in a.items()) / norm if norm else 0.0
    return [[cosine(a, b) for b in counts[len(queries):]] for a in counts[:len(queries)]]


def rank(query, docs, count, model=None):
    if not docs:
        return []
    scores = similarities([query], [d["title"] + " " + d["text"] for d in docs], model)[0]
    return [docs[i] for i in sorted(range(len(docs)), key=lambda i: -scores[i])[:count]]


class Serper:
    def __init__(self, language):
        self.headers = {"X-API-KEY": credential("SERPER_API_KEY")}
        self.language = language

    def search(self, query, count):
        result = post("https://google.serper.dev/search", self.headers,
                      {"q": query, "num": count, "hl": self.language})
        return result.get("organic", [])[:count]

    def related(self, topic, count):
        rows = self.search(f"site:{self.language}.wikipedia.org {topic}", count + 1)
        titles = [r.get("title", "").split(" - ")[0].strip() for r in rows]
        return [t for t in titles if t and t.casefold() != topic.casefold()][:count]

    def find(self, query, count):
        results = []
        for row in self.search(query, count):
            url = canonical(row.get("link", ""))
            if not url:
                continue
            text = row.get("snippet", "")
            try:
                page = post("https://scrape.serper.dev", self.headers, {"url": url})
                text = page.get("text") or text
            except (TimeoutError, OSError, RuntimeError, ValueError):
                if not text:
                    continue
            chunks = [text[i:i+1000] for i in range(0, len(text), 1000) if text[i:i+1000].strip()]
            if chunks:
                passages = [{"title": row.get("title", url), "url": url, "text": c} for c in chunks]
                results.append(rank(query, passages, 1)[0])
        return results


class Corpus:
    def __init__(self, docs):
        self.docs = []
        for row in docs:
            url = canonical(row["url"])
            if url and row["title"].strip() and row["text"].strip():
                self.docs.append({"title": row["title"], "url": url, "text": row["text"]})
        if not self.docs:
            raise ValueError("No usable source records")

    def related(self, topic, count):
        return [d["title"] for d in self.docs if d["title"].casefold() != topic.casefold()][:count]

    def find(self, query, count):
        return rank(query, self.docs, count)


def merge(sources, hits):
    by_url = {d["url"]: d for d in sources}
    changed = set()
    for hit in hits:
        url = canonical(hit["url"])
        if not url or not hit["text"].strip():
            continue
        if url in by_url:
            current = by_url[url]
            if hit["text"] not in current["text"]:
                current["text"] += "\n" + hit["text"]
                changed.add(current["id"])
        else:
            item = {**hit, "url": url, "id": len(sources) + 1}
            sources.append(item)
            by_url[url] = item
            changed.add(item["id"])
    return changed


def lookup(topic, question, model, search, cfg):
    prompts = model.ask("queries", "Decompose the question, then rewrite each part as a concise search "
                        "query. Return {queries: [one to three keyword strings]}.", topic=topic, question=question)
    queries = prompts["queries"]
    if not isinstance(queries, list) or not 1 <= len(queries) <= 3 or not all(isinstance(q, str) and q.strip() for q in queries):
        raise ValueError("Expected one to three nonempty queries")
    hits = []
    for q in dict.fromkeys(queries):
        merge(hits, search.find(q, cfg["results_per_query"]))
    return rank(question, hits, cfg["results_per_query"], cfg.get("encoder"))


def retrieve(topic, model, search, cfg):
    n = cfg["perspectives"]
    related = search.related(topic, n)
    roles = model.ask("roles", "Propose exactly count distinct specialist editor perspectives, excluding "
                      "basic facts. Return {roles: [strings]}.", topic=topic, related=related, count=n)["roles"]
    if (not isinstance(roles, list) or len(roles) != n
            or not all(isinstance(r, str) and r.strip() for r in roles)
            or len({r.strip().casefold() for r in roles + ["Basic facts"]}) != n + 1):
        raise ValueError("Wrong number of distinct perspectives")

    def interview(role):
        history, evidence = [], []
        for _ in range(cfg["turns"]):
            question = model.ask("question", "Ask one specific follow-up using the history. Return {question: string}.",
                                 topic=topic, role=role, history=history)["question"]
            hits = lookup(topic, question, model, search, cfg)
            merge(evidence, hits)
            answer = model.ask("answer", "Summarize only the evidence. Identify missing information. "
                               "Return {answer: string}.", question=question, sources=hits)["answer"]
            history.append({"question": question, "answer": answer, "urls": [d["url"] for d in hits]})
        return {"role": role, "history": history}, evidence

    sources, conversations = [], []
    with ThreadPoolExecutor(cfg["workers"]) as pool:
        for dialogue, hits in pool.map(interview, ["Basic facts", *roles]):
            conversations.append(dialogue)
            merge(sources, hits)
    if not sources:
        raise ValueError("No usable evidence found. Check the topic, corpus, or search provider.")
    return sources, conversations
