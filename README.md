# Chunked Caesars

> **Thesis: base-level chunking measurably improves RAG performance in modern LLM environments.** You don't need a paid AI parser, embeddings, or a vector database. Splitting a long book at its natural chapter boundaries is enough to move the needle.
>
> The chunker script in this repo was **built with Claude (Anthropic) using a simple pypdf-based approach** — about 200 lines of Python, no API keys, no external services. On a 10-question NotebookLM benchmark, the chunked notebook scored **10/10** versus the unchunked PDF's **8/10**.

---

## What this project is

A small, reproducible A/B test answering one question:

> *Does pre-chunking a long book at its natural chapter boundaries improve Google NotebookLM's answer quality?*

The book under test is *The Lives of the Twelve Caesars* by Suetonius (Thomson/Forester translation, 355 pages, ~235K words, public domain via [Project Gutenberg #6386](https://www.gutenberg.org/ebooks/6386)). Two NotebookLM notebooks were created:

- **Notebook A (control):** the raw 355-page PDF, uploaded as one source.
- **Notebook B (chunked):** the same content split into 16 chapter-aligned Markdown files (one per Life, plus front matter, supplements, footnotes, and index).

Both notebooks were given the same 10 factual questions. Answers were scored 1 (correct) or 0 (wrong/missing).

---

## Result

| | Score | Accuracy |
|---|---|---|
| **Chunked notebook** | **10 / 10** | **100%** |
| Unchunked notebook | 8 / 10 | 80% |

Both losses in the unchunked notebook were the **same failure mode**: NotebookLM's retriever told it *"the provided sources do not contain that information"* when the information was clearly there. Chunking didn't just win — it fixed the right kind of problem (retrieval misses on facts buried in long passages).

Full Q&A: [`results/results.csv`](results/results.csv).

---

## Why "base-level" chunking is the interesting finding

Modern LLM stacks (NotebookLM, ChatGPT projects, Claude Projects, Gemini files) all do retrieval-augmented generation under the hood. There's a whole industry of paid chunking services — LlamaParse, Reducto, Chunkr, Unstructured.io — that promise better RAG performance through layout-aware AI parsing.

For a clean prose book like Suetonius, **none of that is necessary**. A ~200-line Python script that:

1. Extracts text from the PDF page by page (`pypdf`),
2. Slices the text along the chapter boundaries listed in the table of contents,
3. Promotes the existing Roman-numeral section markers (`I.`, `II.`, ...) to Markdown headings,
4. Adds a YAML metadata block at the top of each file,

…is enough to take NotebookLM from 80% to 100% on this benchmark. The "trick" is just respecting the structure that's already in the source. No AI, no embeddings, no API keys.

This matters because it sets a **baseline**. If you're evaluating a paid chunking service, the bar to clear is *"does it do measurably better than basic structure-aware chunking?"* — not *"does it do better than no chunking at all?"*.

---

## What's in this repo

```
chunked-caesars/
├── README.md                         <-- you are here
├── LICENSE                           <-- MIT for code; chunked text is public domain
├── chunker.py                        <-- the chunking script (~200 lines, no API keys)
├── chunks/                           <-- the 16 ready-to-upload Markdown files
│   ├── 00_front_matter.md
│   ├── 01_julius_caesar.md
│   ├── ... (12 Caesars, 1 supplement, footnotes, index)
│   ├── 15_index.md
│   └── _manifest.json
├── results/
│   ├── results.csv                   <-- the 10-question test data
│   └── test-results.pdf              <-- original spreadsheet export
└── TIMELINE.md                       <-- chronological project log
```

---

## How the chunking works

Each Markdown file represents one logical unit of the book — one Life per file, plus the front matter, the appended *Lives of Grammarians* section, the translator's footnotes, and the back-of-book index. Inside each file, Suetonius's own Roman-numeral section markers (`I.`, `II.`, ..., `LXXXIII.`) are promoted to Markdown headings (`## §I.`, `## §II.`, ...) so NotebookLM has natural break points.

A YAML frontmatter block at the top of each file gives the retriever cheap structured metadata:

```yaml
---
type: biography
caesar: Galba
latin_name: Sergius Sulpicius Galba
reign: 68-69 AD
era: Year of the Four Emperors
order: 7
source_pages: 208-215
slug: 07_galba
---
```

The pipeline is just `pypdf` (raw text extraction) + Python `re` (section detection, page-number scrubbing, hyphen-join). See [`chunker.py`](chunker.py).

---

## Reproducing the chunks

```bash
pip install pypdf

# Download the source PDF from Project Gutenberg
curl -L https://www.gutenberg.org/cache/epub/6386/pg6386.pdf -o suetonius.pdf

python chunker.py suetonius.pdf ./chunks
```

This produces 16 `.md` files plus a `_manifest.json`. Total output is ~235K words — about 99.9% of the source PDF's word count, with the missing 0.1% being page-number footers and hyphenation cleanup.

> **Heads up on page ranges:** the script uses page numbers from the specific Project Gutenberg PDF used in this experiment. If you use a different edition, the page boundaries in the `SECTIONS` table inside `chunker.py` may need to be adjusted by ±1-2 pages.

---

## Reproducing the experiment

1. Create two notebooks in [Google NotebookLM](https://notebooklm.google.com).
2. **Notebook A:** upload the original PDF as a single source.
3. **Notebook B:** upload all 16 `.md` files from `chunks/` as separate sources.
4. Ask both notebooks the same questions and score the answers (1 = correct, 0 = wrong/missing). The 10-question set used here is in [`results/results.csv`](results/results.csv).

---

## Caveats

- **n = 10** is a small sample. The direction of the result is clean (chunked is never worse, and it's better twice), but stronger conclusions need a larger and more adversarial test set.
- **Both retrieval misses** in the unchunked notebook were on questions where the answer is a single word or short phrase buried in a long passage — the failure mode chunking is *designed* to fix. The experiment didn't really stress-test the chunked version.
- **NotebookLM evolves.** Google iterates on the retrieval pipeline; a re-run in six months might produce different numbers. Date of test: 8 May 2026.
- **Genre matters.** This works for clean prose books with obvious chapter boundaries. For visually complex documents (financial filings, scanned scans, scientific papers with tables), layout-aware AI parsers like [Reducto](https://reducto.ai/) or [LlamaParse](https://www.llamaindex.ai/) are likely to outperform a base-level approach.

---

## Credits

The chunker script was **built with Claude (Anthropic) using a simple pypdf-based approach** — that's the entire technical contribution on the chunking side. The thesis, project design, chunking strategy (one file per Life), question set, and NotebookLM evaluation are mine.

**Tooling actually used:** [`pypdf`](https://pypi.org/project/pypdf/) for text extraction; Python's standard `re` module for section detection and noise cleanup; ~200 lines of custom Python in [`chunker.py`](chunker.py).

**Considered but not used:**

- **[LlamaParse](https://www.llamaindex.ai/) / LlamaCloud** — tried via the web UI as a sanity check; not used in the final pipeline because the chapter boundaries were obvious from the printed table of contents and didn't need AI parsing.
- **[Unstructured.io](https://unstructured.io/)** — its `chunk_by_title` does conceptually the same thing as `chunker.py`. Skipped due to install footprint; would be a clean swap-in for a more general project.
- **[Reducto](https://reducto.ai/) / [Chunkr](https://chunkr.ai/) / [Docling](https://github.com/DS4SD/docling)** — layout-aware parsers built for tax forms, financial filings, and scientific papers with complex tables. Overkill for a clean digitally-typeset prose book.

---

## License

Code is MIT-licensed (see [LICENSE](LICENSE)). The chunked text is in the public domain — Suetonius died ~122 AD and the Thomson translation is from 1796 — and is reproduced here from [Project Gutenberg eText #6386](https://www.gutenberg.org/ebooks/6386).
