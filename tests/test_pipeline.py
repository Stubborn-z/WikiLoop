import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from wikiloop.cli import main, save_run
from wikiloop.client import Chat
from wikiloop.coordinator import generate
from wikiloop.demo import CONFIG, DOCUMENTS, TOPIC, ExampleModel, demo
from wikiloop.evaluation import evaluate, heading_soft_recall, overlap, verifiability
from wikiloop.retrieval import Corpus, Serper, canonical, merge
from wikiloop.writing import claims, markdown


class EditingModel(ExampleModel):
    def ask(self, task, instruction, **data):
        if task == "validate":
            return {"valid": [{"index": 0, "section": "Opening"}]}
        result = super().ask(task, instruction, **data)
        if task == "review":
            for row in result["ratings"]:
                if row["section"] == "Opening" and row["criterion"] == "Neutral":
                    row.update(action="polish", score=3, request="Use a neutral tone.")
        if task == "section" and "Use a neutral tone." in data["feedback"]:
            result["claims"][0]["text"] = "The facility opened in 2004."
        return result


class WikiLoopTests(unittest.TestCase):
    def test_subheadings_and_order(self):
        run = demo()
        section = run["article"]["sections"][0]
        section["subheadings"] = ["Site", "Launch"]
        rows = [{"text": "B.", "citations": [1], "subheading": "Launch"},
                {"text": "A.", "citations": [1], "subheading": "Site"}]
        section["claims"] = claims(rows, {1}, section["subheadings"])
        rendered = markdown(run["article"], run["sources"], "zh")
        self.assertLess(rendered.index("### Site"), rendered.index("### Launch"))
        self.assertIn("## 参考文献", rendered)
        with self.assertRaises(ValueError):
            claims(rows, {1}, ["Other"])

    def test_generate_with_local_corpus_and_mock_chat(self):
        def reply(url, headers, body):
            system, user = body["messages"]
            task = system["content"].removeprefix("Task: ").split(".", 1)[0]
            result = ExampleModel().ask(task, "", **json.loads(user["content"]))
            return {"choices": [{"message": {"content": json.dumps(result)}}]}

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            endpoint = {"model": "fixture", "key_env": "WIKILOOP_TEST_TOKEN"}
            config = dict(CONFIG, writer=endpoint, reviewer=endpoint, encoder=None)
            path = root / "config.json"
            path.write_text(json.dumps(config), encoding="utf8")
            output = root / "article"
            corpus = Path(__file__).resolve().parents[1] / "examples" / "passages.jsonl"
            args = ["wikiloop", "generate", "--topic", TOPIC, "--config", str(path),
                    "--corpus", str(corpus), "--output", str(output)]
            with patch.dict(os.environ, WIKILOOP_TEST_TOKEN="dummy-test-token"), \
                    patch("wikiloop.client.post", side_effect=reply), patch.object(sys, "argv", args):
                main()
            saved = (output / "run.json").read_text(encoding="utf8")
            self.assertNotIn("dummy-test-token", saved)
            self.assertEqual(json.loads(saved)["stop"], "quality_threshold")
            self.assertIn("## Public nights", (output / "article.md").read_text(encoding="utf8"))

    def test_obsolete_feedback_and_stop(self):
        run = demo()
        self.assertEqual(run["rounds"][0]["actions"], ["retrieve", "adapt_outline", "rewrite"])
        self.assertEqual(run["rounds"][0]["valid_outline"], [])
        self.assertEqual(run["stop"], "quality_threshold")
        self.assertEqual(len(run["initial"]["sections"]), 2)
        self.assertEqual(len(run["article"]["sections"]), 3)
        self.assertEqual([s["id"] for s in run["sources"]], [1, 2, 3])
        self.assertEqual(set(run["rounds"][0]["reviews"]), {"content", "structure", "style", "credibility"})

    def test_priority_and_iteration_limit(self):
        model = EditingModel()
        run = generate(TOPIC, dict(CONFIG, rounds=1), model, model, Corpus(DOCUMENTS))
        self.assertEqual(run["stop"], "round_limit")
        self.assertEqual(run["rounds"][0]["actions"],
                         ["retrieve", "adapt_outline", "revise_outline", "rewrite", "polish"])
        self.assertEqual(run["article"]["sections"][0]["claims"][0]["text"], "The facility opened in 2004.")
        self.assertEqual(run["article"]["sections"][1], run["initial"]["sections"][1])

    def test_threshold_before_retrieval(self):
        model = ExampleModel()
        run = generate(TOPIC, dict(CONFIG, threshold=4), model, model, Corpus(DOCUMENTS))
        self.assertEqual(run["article"], run["initial"])
        self.assertEqual(run["stop"], "quality_threshold")
        self.assertEqual(len(run["rounds"]), 1)

    def test_evidence_and_invalid_citations(self):
        self.assertIsNone(canonical("https://zh.wikipedia.org/wiki/文章"))
        self.assertIsNone(canonical("http://127.0.0.1/data"))
        docs = []
        merge(docs, [DOCUMENTS[0], dict(DOCUMENTS[0], url=DOCUMENTS[0]["url"] + "?utm_campaign=a#h")])
        self.assertEqual(len(docs), 1)
        with self.assertRaises(ValueError):
            claims([{"text":"Unsupported", "citations":[2]}], {1})
        with self.assertRaises(ValueError):
            claims([{"text":"Uncited", "citations":[]}], {1})

    def test_verification_includes_uncited_claims_and_redundancy(self):
        article = {"lead": [{"text":"A", "citations":[1,2]}, {"text":"C", "citations":[]}],
                   "sections":[{"claims":[{"text":"AB", "citations":[1,2]}]}]}
        sources = [{"id":1,"text":"A"}, {"id":2,"text":"B"}]
        report = verifiability(article, sources, lambda text, refs: set(text) <= set(refs))
        self.assertAlmostEqual(report["citation_recall"], 2/3)
        self.assertAlmostEqual(report["citation_precision"], 3/4)

    def test_reference_and_judges(self):
        class Judge:
            def __init__(self, number):
                self.name = str(number)
                self.number = number
            def grade(self, item, rubric):
                return self.number
        run = demo()
        report = evaluate(run, run, [Judge(3), Judge(5)])
        self.assertEqual(len(report["mean"]), 7)
        self.assertEqual(set(report["mean"].values()), {4})
        self.assertEqual(report["ROUGE-L"], 1)
        self.assertEqual(overlap("天文台", "天文台")["ROUGE-1"], 1)
        self.assertEqual(heading_soft_recall(["First", "Second"], ["First"], None), 0.5)
        self.assertIsNone(heading_soft_recall([], ["First"], None))

    def test_cli_round_trip_and_existing_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "demo"
            with patch.object(sys, "argv", ["wikiloop", "demo", "--output", str(target)]):
                main()
            self.assertIn("Public nights", (target / "article.md").read_text(encoding="utf8"))
            with self.assertRaises(FileExistsError):
                save_run(target, demo(), "en")
            ref = Path(__file__).resolve().parents[1] / "examples/reference.json"
            args = ["wikiloop", "evaluate", "--run", str(target/"run.json"), "--reference", str(ref)]
            with patch.object(sys, "argv", args), redirect_stdout(io.StringIO()) as buf:
                main()
            self.assertGreater(json.loads(buf.getvalue())["ROUGE-L"], 0)

    def test_search_and_chat_contracts(self):
        with patch.dict(os.environ, {"SERPER_API_KEY":"fixture"}), patch("wikiloop.retrieval.post") as post:
            post.side_effect = [{"organic": [{"title":"A","link":"https://example.org/a"},
                                              {"title":"Blocked","link":"https://en.wikipedia.org/wiki/A"}]},
                                {"text":"Source passage."}]
            self.assertEqual(Serper("en").find("source", 2)[0]["text"], "Source passage.")
            self.assertEqual(post.call_count, 2)
        with patch("wikiloop.client.post") as post:
            post.return_value = {"choices":[{"message":{"content":'{"score": 4}'}}]}
            chat = Chat({"model":"fixture"}, "zh")
            self.assertEqual(chat.grade({"text":"测试"}, "Test"), 4)
            post.return_value = {"choices":[{"message":{"content":"feedback [RESULT] 3"}}]}
            scorer = Chat({"model":"fixture","format":"prometheus"}, "en")
            self.assertEqual(scorer.grade({"text":"abc","kind":"article","topic":"T"}, "Test"), 3)


if __name__ == "__main__":
    unittest.main()
