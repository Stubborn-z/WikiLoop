<h1 align="center">WikiLoop</h1>

<p align="center">
  <strong>A Closed-Loop Iterative Optimization Framework for<br>Automatic Wiki-Style Article Generation</strong>
</p>

<p align="center">
  Guo-Biao Zhang · Zhijing Wu<sup>✉</sup> · Tian Lan · Ding-Yuan Liu · Yu-Shi Zhu · Xian-Ling Mao<br>
  <em>Beijing Institute of Technology</em>
</p>

<p align="center">
  <a href="#results"><img src="assets/benchmarks.svg" width="430" alt="4 benchmarks, 5 backbones, 2 languages"></a>
</p>

<p align="center">
  <a href="#framework">Framework</a> ·
  <a href="#case-study">Case study</a> ·
  <a href="#results">Results</a> ·
  <a href="#datasets">Datasets</a> ·
  <a href="#repository-structure">Code</a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="#citation">Citation</a>
</p>

**WikiLoop** turns a topic into a structured, cited article and uses feedback on the draft to decide what to revisit. A missing source calls for another search. A confusing timeline may require a new outline. A biased phrase may need only a local edit.

<p align="center">
  <img src="assets/overview.png" width="660" alt="A one-shot pipeline keeps sources and structure fixed. WikiLoop lets reviewers send the draft back to retrieval, planning or writing.">
</p>

> **Try WikiLoop** · [Run the offline example](#quick-start) · [Explore the code](src/wikiloop/) · [Configure models](configs/paper.json) · [Download paper results](assets/article-results.csv)

## Framework

Given a topic, WikiLoop retrieves sources from several perspectives, builds an outline and drafts cited sections in parallel. Four reviewers assess **content, credibility, structure and encyclopedic style**. Each provides scores, reasons and suggested changes.

The **decision coordinator** handles requests in dependency order. After each change, it checks whether the remaining feedback still applies.

| Priority | Reviewer finding | Coordinator action |
| :---: | --- | --- |
| 1 | A claim lacks supporting evidence. | Retrieve additional sources and update the outline to reflect the evidence. |
| 2 | The section order obscures the timeline. | Reorganize the outline and rewrite the affected sections. |
| 3 | A sentence uses promotional language. | Revise the wording while preserving supported facts and citations. |

For example, a new source may resolve a gap that prompted a reviewer to suggest deleting a paragraph. The coordinator checks that suggestion again before removing anything.

<p align="center">
  <a href="assets/framework.png"><img src="assets/framework.png" width="920" alt="The five WikiLoop modules and the paths that carry retrieval, outline and writing feedback back to each module."></a>
  <br><sub>Figure 2 · The five modules of WikiLoop. Select the figure to view it at full resolution.</sub>
</p>

## Case study

In the first draft of **Taylor Hawkins**, the career section describes his work with Alanis Morissette and Foo Fighters before mentioning his earlier work with Sass Jordan. The revision moves that experience to the beginning, changes the heading from *Career* to *Music Career* and corrects the account of how Hawkins joined Foo Fighters.

<p align="center">
  <a href="assets/example.png"><img src="assets/example.png" width="920" alt="Side-by-side drafts of the Taylor Hawkins article. The revision reorders career events, revises the section title and explains that Hawkins volunteered when Grohl asked for recommendations."></a>
  <br><sub>Figure 6 · The initial draft (left) and the revised article (right).</sub>
</p>

## Results

Across **all 20 dataset–backbone combinations**, WikiLoop scored higher than WikiAutoGen on each of the four article rubrics. The table shows selected results on a 1–5 scale. Parentheses give the point difference from WikiAutoGen with the same backbone.

| Dataset | Backbone | Relevance | Breadth | Interest | Organization |
| --- | --- | ---: | ---: | ---: | ---: |
| FreshWiki | GPT-4o | **4.58** (+0.39) | **4.48** (+0.30) | **4.60** (+0.34) | **4.42** (+0.42) |
| WikiGenBench | GPT-4o | **4.42** (+0.24) | **4.36** (+0.11) | **4.32** (+0.17) | **4.30** (+0.18) |
| WLC | GPT-4o | **4.37** (+0.25) | **4.30** (+0.15) | **4.28** (+0.16) | **4.30** (+0.21) |
| ChineseWiki | DeepSeek-R1 | **4.28** (+0.13) | **4.34** (+0.16) | **4.30** (+0.13) | **4.22** (+0.14) |

[Full article results (CSV)](assets/article-results.csv) · Tables 5–8 cover six methods, five backbones and four datasets. Each row includes the four rubric scores, citation recall and precision, ROUGE-1, ROUGE-L and METEOR.

**Automatic evaluation.** The reported rubric scores average the ratings of GPT-5.2, Gemini-3-Pro-Preview and Prometheus-7B-v2.0. These judges are separate from the GPT-5 reviewers that guide revision.

**Human evaluation.** Three evaluators rated 40 article pairs in a blind comparison across the English benchmarks. Organization showed the largest gain, from **4.1 to 4.5**. The share of organization ratings of at least 4 rose from **70.0% to 83.3%** (120 ratings per method, Table 10).

<details>
<summary><strong>How much does each revision round contribute?</strong></summary>

The main experiments allowed up to two rounds. In a separate convergence study, a third round changed each rubric score by at most 0.01 points (Table 14).

| Stage | Relevance | Breadth | Interest | Organization |
| --- | ---: | ---: | ---: | ---: |
| Initial draft | 4.00 | 3.87 | 3.94 | 3.96 |
| Round 1 | 4.37 | 4.25 | 4.34 | 4.20 |
| **Round 2** | **4.58** | **4.48** | **4.60** | **4.42** |
| Round 3 | 4.59 | 4.48 | 4.61 | 4.43 |

</details>

<details>
<summary><strong>Outline quality, citations and cost on FreshWiki with GPT-4o</strong></summary>

| Metric | WikiAutoGen | WikiLoop |
| --- | ---: | ---: |
| Heading soft recall ↑ | 83.10 | **88.62** |
| Citation recall ↑ | 85.90 | **87.74** |
| Citation precision ↑ | 86.04 | **88.85** |
| Minutes per article ↓ | **4.55** | 5.34 |
| USD per article ↓ | **0.39** | 0.43 |

The extra review and revision steps come with a trade-off. In the reported setup, WikiLoop took 0.79 minutes longer and cost USD 0.04 more per article (Tables 4, 5 and 12).

</details>

## Datasets

The study evaluates English and Chinese articles. Counts refer to the reference articles used in the paper. The [source list](data/external_data_source.txt) provides attribution and access details for the three English benchmarks.

| Benchmark | Language | Articles | Resource |
| --- | --- | ---: | --- |
| FreshWiki | English | 100 | [STORM datasets](https://github.com/stanford-oval/storm#freshwiki) |
| WikiGenBench | English | 309 | [WikiGenBench dataset](https://github.com/zhzihao/WikiGenBench/tree/main/dataset) |
| Wiki Live Challenge (WLC) | English | 100 | [2025_Mar_Nov release](https://github.com/WangShao2000/Wiki_Live_Challenge/tree/main/data/2025_Mar_Nov) |
| ChineseWiki | Chinese | 100 | [Page extraction script](data/zh_wikipage_extractor.py) |

**ChineseWiki** draws on frequently edited Chinese Wikipedia pages from January 2023 to January 2025. The study retained articles rated Grade A or higher with a WikiRank score of at least 90, then sampled 100 articles of at most 4,000 words each. The extractor reads live pages. It does not reproduce the original selection or the historical snapshot.

Please credit the original dataset creators and check each source’s terms before reusing or redistributing the data.

## Repository structure

```text
WikiLoop/
├── assets/                    Paper figures and reported results
├── configs/paper.json         Model endpoints and loop settings
├── data/                      Dataset links and Chinese Wikipedia extractor
├── examples/                  Fictional evidence and a reference article
├── src/wikiloop/
│   ├── cli.py                 demo, generate and evaluate commands
│   ├── client.py              Chat and search API transport
│   ├── retrieval.py           Editor conversations, search, filtering and ranking
│   ├── planning.py            Draft outline, evidence grounding and revisions
│   ├── writing.py             Parallel sections, deduplication, lead and Markdown
│   ├── review.py              Four reviewers and feedback validation
│   ├── coordinator.py         Algorithm 1 and stopping conditions
│   ├── evaluation.py          Rubric scores, citation checks and reference metrics
│   ├── rubrics.json           Tables 2, 3 and 20 from the manuscript
│   └── demo.py                Scripted offline model and fictional evidence
├── tests/test_pipeline.py     Offline regression tests
└── pyproject.toml             Installation and optional dependencies
```

## Quick start

### Run the offline example

Use Python 3.10 or newer. Run these commands from a fresh checkout.

```bash
git clone https://github.com/Stubborn-z/WikiLoop.git
cd WikiLoop
python -m pip install -e .
python -m wikiloop demo --output runs/demo
python -m wikiloop evaluate --run runs/demo/run.json --reference examples/reference.json
python -m unittest discover -s tests -v
```

The demo uses a fictional observatory and scripted model responses. A reviewer requests evidence about public observing nights. Retrieval supplies the missing source, the planner adds a section, and the coordinator drops a redundant outline request. The second review meets the threshold. Compare `initial.md` with `article.md`, then inspect `run.json` for the sources, conversations, scores and actions. Each run requires a new output directory.

### Generate an article

Install the semantic encoder and set `OPENAI_API_KEY` and `SERPER_API_KEY` in your environment. The first semantic run downloads the configured Sentence Transformer. Live generation sends queries to Serper and article material to the configured model providers and may incur charges.

```bash
python -m pip install -e ".[semantic]"
python -m wikiloop generate --topic "Taylor Hawkins" --language en --config configs/paper.json --output runs/hawkins
```

Use `--language zh` for Chinese. To search local sources, pass `--corpus examples/passages.jsonl` with the topic `"Meridian Observatory"`. This replaces Serper with local retrieval and still uses the configured writer and reviewers. Each UTF-8 JSONL record needs a `title`, `url` and `text`. Use the supplied passages only for demonstration.

The [configuration](configs/paper.json) follows Section 4.3 with five specialist perspectives plus a basic-facts editor, five turns per perspective, up to five results per query, and at most two revision rounds. A minimum review score of 5 stops revision early. For smaller trials, reduce `perspectives`, `turns` and `results_per_query`. Set `encoder` to `null` to use token cosine similarity during generation.

### Evaluate a generated article

The reference-based command above computes ROUGE-1 and ROUGE-L F1. It accepts a second WikiLoop run or the JSON produced by the Chinese extractor. Chinese characters are tokenized individually. For heading soft recall and METEOR, install the optional dependencies and WordNet, then use the following command with a matching reference.

```bash
python -m pip install -e ".[semantic,evaluation]"
python -m nltk.downloader wordnet
python -m wikiloop evaluate --run runs/demo/run.json --reference examples/reference.json --semantic --meteor
```

For independent rubric scores and citation checks, configure the [judge endpoints](configs/paper.json) first. Each entry uses an OpenAI-compatible chat endpoint. The study profile expects OpenAI and Gemini credentials (`OPENAI_API_KEY`, `GEMINI_API_KEY`) and a locally served Prometheus model at `http://127.0.0.1:8000/v1`. Update model IDs and endpoints for your deployment. The `format` setting selects Prometheus-style grading. For an alternative entailment model, supply an `nli` entry with the same fields as `reviewer`.

```bash
python -m wikiloop evaluate --run runs/hawkins/run.json --config configs/paper.json --judges --citations
```

Rubric results include individual judges and their mean on a 1–5 scale. Overlap, heading recall and citation scores are fractions in [0, 1]. Citation checks use the saved passages and the entailment decisions in Appendix A.3. The implementation uses the reviewer endpoint for entailment by default.

### Implementation scope

This is a reference implementation reconstructed from the manuscript. It uses direct chat requests, newly written prompts and configurable retrieval in place of the study's DSPy setup. Search uses Serper results and extracted passages, falling back to snippets when page text is unavailable. Wikipedia titles inform perspective selection, while the evidence filter excludes Wikipedia pages. The paper's reported results are preserved in the [results table](assets/article-results.csv). Live runs depend on model availability, search results and settings.

### Extract a Chinese Wikipedia article

From the repository root, install the extractor dependencies and run the script. The [extractor](data/zh_wikipage_extractor.py) downloads the [Chinese named entity recognition model](https://huggingface.co/ckiplab/bert-base-chinese-ner) on first use and needs access to Chinese Wikipedia. It uses a CUDA device when available and otherwise runs on CPU.

```bash
python -m pip install -e ".[extractor]"
python data/zh_wikipage_extractor.py --url "https://zh.wikipedia.org/wiki/人工智能" --output_dir output
```

The script writes a structured record to `output/json/人工智能.json` and a readable article with numbered references to `output/txt/人工智能.txt`. The JSON contains the title, URL, summary, nested sections, references and named entities.

<details>
<summary><strong>Extract several pages from a CSV file</strong></summary>

Save a UTF-8 file named `pages.csv` in the repository root with a lowercase `url` header.

```csv
url
https://zh.wikipedia.org/wiki/人工智能
https://zh.wikipedia.org/wiki/机器学习
```

```bash
python data/zh_wikipage_extractor.py --batch --batch_file pages.csv --output_dir output
```

The extractor writes a JSON file and a text file for each successfully processed page. Use a new output directory to keep earlier versions of the same pages.

</details>

## Citation

```bibtex
@misc{zhang2026wikiloop,
  title  = {{WikiLoop}: A Closed-Loop Iterative Optimization Framework for Automatic Wiki-Style Article Generation},
  author = {Zhang, Guo-Biao and Wu, Zhijing and Lan, Tian and Liu, Ding-Yuan and Zhu, Yu-Shi and Mao, Xian-Ling},
  year   = {2026},
  note   = {Manuscript},
  url    = {https://github.com/Stubborn-z/WikiLoop}
}
```

For questions about the data or extraction script, please [open an issue](https://github.com/Stubborn-z/WikiLoop/issues).
