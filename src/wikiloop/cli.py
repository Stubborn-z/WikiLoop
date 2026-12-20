"""Command-line entry points. All files use UTF-8."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from .client import Chat
from .coordinator import generate
from .demo import demo
from .evaluation import evaluate
from .retrieval import Corpus, Serper
from .writing import markdown


def read(path):
    return Path(path).read_text(encoding="utf-8-sig")


def save_run(path, run, language):
    target = Path(path).resolve()
    if target.exists():
        raise FileExistsError(f"Use a new output directory: {target}")
    target.parent.mkdir(parents=True, exist_ok=True)
    run["language"] = language
    with TemporaryDirectory(dir=target.parent) as temp:
        stage = Path(temp) / "run"
        stage.mkdir()
        for key, name in (("article", "article.md"), ("initial", "initial.md")):
            text = markdown(run[key], run["sources"], language)
            if run.get("mode"):
                text = "> Scripted demo · Fictional content and sources\n\n" + text
            (stage / name).write_text(text, encoding="utf8")
        (stage / "run.json").write_text(json.dumps(run, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
        stage.rename(target)


def main():
    parser = argparse.ArgumentParser(prog="wikiloop", description="Generate and evaluate cited wiki-style articles")
    commands = parser.add_subparsers(dest="command", required=True)
    example = commands.add_parser("demo", help="Run a fictional offline example")
    example.add_argument("--output", required=True)
    gen = commands.add_parser("generate", help="Generate an article with live models")
    gen.add_argument("--config", default="configs/paper.json")
    gen.add_argument("--topic", required=True)
    gen.add_argument("--language", choices=["en", "zh"], default="en")
    gen.add_argument("--corpus", help="Local UTF-8 JSONL passages instead of web search")
    gen.add_argument("--output", required=True)
    ev = commands.add_parser("evaluate", help="Print a JSON score report")
    ev.add_argument("--run", required=True)
    ev.add_argument("--reference", help="A run.json or Chinese extractor JSON")
    ev.add_argument("--config", default="configs/paper.json")
    ev.add_argument("--judges", action="store_true", help="Use configured independent LLM judges")
    ev.add_argument("--citations", action="store_true", help="Use the configured entailment model")
    ev.add_argument("--semantic", action="store_true", help="Compute heading soft recall")
    ev.add_argument("--meteor", action="store_true", help="Use NLTK METEOR")
    args = parser.parse_args()
    try:
        if args.command == "demo":
            save_run(args.output, demo(), "en")
        elif args.command == "generate":
            if Path(args.output).exists():
                parser.error("Select a new output directory")
            cfg = json.loads(read(args.config))
            language = args.language
            search = Corpus([json.loads(line) for line in read(args.corpus).splitlines() if line.strip()]) if args.corpus else Serper(language)
            run = generate(args.topic, cfg, Chat(cfg["writer"], language), Chat(cfg["reviewer"], language), search)
            run["configuration"] = {k: cfg[k] for k in ("perspectives", "turns", "results_per_query",
                                    "rounds", "threshold", "workers", "sources_per_section", "encoder") if k in cfg}
            for role in ("writer", "reviewer"):
                run["configuration"][role] = {k: cfg[role][k] for k in ("model", "temperature", "top_p") if k in cfg[role]}
            save_run(args.output, run, language)
        else:
            if not (args.reference or args.judges or args.citations):
                parser.error("Provide --reference, --judges or --citations")
            if (args.semantic or args.meteor) and not args.reference:
                parser.error("--semantic and --meteor require --reference")
            run = json.loads(read(args.run))
            cfg = json.loads(read(args.config)) if args.judges or args.citations or args.semantic else {}
            language = run.get("language", "en")
            judges = [Chat(j, language) for j in cfg["judges"]] if args.judges else []
            nli = Chat(cfg.get("nli", cfg["reviewer"]), language) if args.citations else None
            reference = json.loads(read(args.reference)) if args.reference else None
            scores = evaluate(run, reference, judges, nli, cfg["encoder"] if args.semantic else None,
                              args.meteor, cfg.get("workers", 4))
            print(json.dumps(scores, ensure_ascii=False, indent=2, allow_nan=False))
    except (ValueError, OSError, RuntimeError, KeyError, ImportError, LookupError, TypeError) as exc:
        parser.error(str(exc))
