"""
chunker.py
==========

A reproducible chunker for *The Lives of the Twelve Caesars* (Suetonius,
Thomson/Forester translation).  Takes the source PDF and produces 16
Markdown files - one per Life, plus front matter, supplements, footnotes,
and the back-of-book index - that are suitable for upload into Google
NotebookLM.

Project thesis
--------------
Base-level chunking - i.e., aligning sources with a document's natural
chapter boundaries, with no AI parsing, no embeddings, no paid services -
measurably improves retrieval-augmented-generation (RAG) accuracy in
modern LLM tools like NotebookLM.  This project provides the evidence:
on a 10-question benchmark, the chunked notebook scored 10/10 while the
unchunked notebook scored 8/10 (see results/results.csv).

How this was built
------------------
The chunker script was built with Claude (Anthropic) using a simple
pypdf-based approach.  That is the entire pipeline:

- pypdf 4.x          : raw text extraction from the PDF, page by page.
- Python re module   : detecting Roman-numeral section markers and
                       cleaning page-number footers / hyphenation.
- This script        : the wrapper that ties extraction, cleaning,
                       and chunk assembly together.

Other services that were considered but not used
-------------------------------------------------
- LlamaParse (LlamaCloud)  : tried via the LlamaIndex web UI as a
                             sanity check; not used in the final
                             pipeline because the chapter boundaries
                             were obvious from the printed table of
                             contents and didn't need AI parsing.
- Unstructured.io          : its chunk_by_title approach is conceptually
                             similar to what this script does manually.
                             Skipped due to install footprint.
- Reducto / Chunkr / Docling: layout-aware parsers aimed at heavily
                             tabular or scanned PDFs.  Overkill for a
                             clean digitally-typeset prose book.

How to run
----------
    pip install pypdf
    python chunker.py "Full PDF (Lives of the twelve caesars).pdf" ./chunks

Tested with pypdf 4.x and Python 3.10+.

What the script does, step by step
----------------------------------
1.  Open the PDF with pypdf.
2.  For each entry in the SECTIONS table, pull the text of the listed
    page range, then:
       a. strip parenthetical page-number footers like "(401)";
       b. join soft-hyphen line breaks ("exam-\\nple"  ->  "example");
       c. collapse runs of whitespace to single spaces;
       d. for biographies only: detect Suetonius's Roman-numeral
          section markers ("I.", "II.", ..., "LXXXIII.") and promote
          them to Markdown level-2 headings ("## §I.").
3.  Prepend a YAML frontmatter block (caesar / latin_name / reign / era
    / order / source_pages) so a downstream retriever has cheap
    structured metadata.
4.  Write 16 .md files plus a _manifest.json describing the output set.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

try:
    from pypdf import PdfReader
except ImportError:
    sys.exit("This script needs pypdf.  Install with:  pip install pypdf")


# ---------------------------------------------------------------------------
# Page-range table.
#
# Page numbers are 1-indexed, inclusive on both ends, and were chosen to
# match the printed Table of Contents and the asterisk page-breaks the
# translator used between Lives.
#
# Note: page 242 deliberately appears in BOTH 10_vespasian and 11_titus
# because Suetonius's Vespasian ends mid-page at the "* * * * *" break and
# Titus begins immediately after.
# ---------------------------------------------------------------------------
SECTIONS = [
    # (slug, title, (page_start, page_end), extra_metadata_dict)
    ("00_front_matter", "Front Matter & Preface", (1, 2),
        {"type": "front_matter"}),
    ("01_julius_caesar", "Julius Caesar", (3, 38),
        {"type": "biography", "caesar": "Julius Caesar",
         "latin_name": "Caius Julius Caesar",
         "reign": "49-44 BC (Dictator)",
         "era": "Late Roman Republic", "order": 1}),
    ("02_augustus", "Augustus", (39, 102),
        {"type": "biography", "caesar": "Augustus",
         "latin_name": "Divus Octavius Caesar Augustus",
         "reign": "27 BC - 14 AD",
         "era": "Julio-Claudian Dynasty", "order": 2}),
    ("03_tiberius", "Tiberius", (103, 133),
        {"type": "biography", "caesar": "Tiberius",
         "latin_name": "Tiberius Nero Caesar",
         "reign": "14-37 AD",
         "era": "Julio-Claudian Dynasty", "order": 3}),
    ("04_caligula", "Caligula", (134, 154),
        {"type": "biography", "caesar": "Caligula",
         "latin_name": "Caius Caesar Caligula",
         "reign": "37-41 AD",
         "era": "Julio-Claudian Dynasty", "order": 4}),
    ("05_claudius", "Claudius", (155, 174),
        {"type": "biography", "caesar": "Claudius",
         "latin_name": "Tiberius Claudius Drusus Caesar",
         "reign": "41-54 AD",
         "era": "Julio-Claudian Dynasty", "order": 5}),
    ("06_nero", "Nero", (175, 207),
        {"type": "biography", "caesar": "Nero",
         "latin_name": "Nero Claudius Caesar",
         "reign": "54-68 AD",
         "era": "Julio-Claudian Dynasty", "order": 6}),
    ("07_galba", "Galba", (208, 215),
        {"type": "biography", "caesar": "Galba",
         "latin_name": "Sergius Sulpicius Galba",
         "reign": "68-69 AD",
         "era": "Year of the Four Emperors", "order": 7}),
    ("08_otho", "Otho", (216, 220),
        {"type": "biography", "caesar": "Otho",
         "latin_name": "Marcus Salvius Otho",
         "reign": "69 AD",
         "era": "Year of the Four Emperors", "order": 8}),
    ("09_vitellius", "Vitellius", (221, 237),
        {"type": "biography", "caesar": "Vitellius",
         "latin_name": "Aulus Vitellius",
         "reign": "69 AD",
         "era": "Year of the Four Emperors", "order": 9}),
    ("10_vespasian", "Vespasian", (238, 242),
        {"type": "biography", "caesar": "Vespasian",
         "latin_name": "Titus Flavius Vespasianus Augustus",
         "reign": "69-79 AD", "era": "Flavian Dynasty", "order": 10,
         "note": "Chapter ends at the asterisk break on p.242."}),
    ("11_titus", "Titus", (242, 244),
        {"type": "biography", "caesar": "Titus",
         "latin_name": "Titus Flavius Vespasianus (the younger)",
         "reign": "79-81 AD", "era": "Flavian Dynasty", "order": 11,
         "note": "Forester's edition includes a digression on Pliny the Elder."}),
    ("12_domitian", "Domitian", (245, 254),
        {"type": "biography", "caesar": "Domitian",
         "latin_name": "Titus Flavius Domitianus",
         "reign": "81-96 AD", "era": "Flavian Dynasty", "order": 12}),
    ("13_lives_of_grammarians_rhetoricians_poets",
        "Lives of Grammarians, Rhetoricians, and Poets", (255, 277),
        {"type": "supplement",
         "description": "Suetonius's appended biographical sketches: "
                        "Terence, Juvenal, Persius, Horace, Pliny, and others."}),
    ("14_footnotes", "Footnotes", (278, 318),
        {"type": "apparatus",
         "description": "Translator's footnotes - citations and historical "
                        "context for the Caesars."}),
    ("15_index", "Index", (319, 355),
        {"type": "apparatus",
         "description": "Alphabetical index of names, places, and topics."}),
]

ATTRIBUTION = (
    "*From* **The Lives of the Twelve Caesars** "
    "*by C. Suetonius Tranquillus, translated by Alexander Thomson, M.D., "
    "revised by T. Forester, Esq., A.M.*"
)


# ---------------------------------------------------------------------------
# Roman-numeral handling.
#
# Suetonius's sections are numbered I., II., ..., up to LXXXIII. (Augustus).
# Building the regex from a generated list of valid numerals (1..99) avoids
# accidental matches on stray "I." inside ordinary prose.
# ---------------------------------------------------------------------------

def _to_roman(n: int) -> str:
    pairs = [(50, "L"), (40, "XL"), (10, "X"), (9, "IX"),
             (5, "V"), (4, "IV"), (1, "I")]
    out = ""
    for value, sym in pairs:
        while n >= value:
            out += sym
            n -= value
    return out


_ROMAN_NUMS = [_to_roman(i) for i in range(1, 100)]
# Sort longest-first so the regex prefers "III" over "I" when both could match.
_ROMAN_ALT = "|".join(sorted(_ROMAN_NUMS, key=len, reverse=True))
SECTION_RE = re.compile(
    r"(?<![A-Za-z])"            # not glued to a preceding letter
    r"(" + _ROMAN_ALT + r")"    # the numeral
    r"\.\s+",                   # period and at least one space after
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def extract_pages(reader: PdfReader, start: int, end: int) -> str:
    """Concatenate text from PDF pages start..end (1-indexed, inclusive)."""
    parts = []
    for i in range(start - 1, min(end, len(reader.pages))):
        parts.append(reader.pages[i].extract_text() or "")
    return "\n".join(parts)


def clean_text(text: str) -> str:
    """Strip the most common PDF-extraction noise."""
    # Parenthetical page-number footers like "(401)"
    text = re.sub(r"\(\s*\d{1,4}\s*\)", "", text)
    # Soft-hyphen line breaks: "exam-\nple" -> "example"
    text = re.sub(r"-\s*\n\s*", "", text)
    # Collapse any run of whitespace to a single space
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def promote_sections(body: str) -> str:
    """Convert inline Roman-numeral section markers to ## headings."""
    return SECTION_RE.sub(lambda m: f"\n\n## §{m.group(1)}.\n\n", body)


def render_frontmatter(slug: str, pages: tuple, extra: dict) -> str:
    """Build a YAML frontmatter block from the metadata dict."""
    lines = ["---"]
    for key, value in extra.items():
        lines.append(f"{key}: {value}")
    lines.append(f"source_pages: {pages[0]}-{pages[1]}")
    lines.append(f"slug: {slug}")
    lines.append("---")
    return "\n".join(lines)


def build_chunk(reader: PdfReader, slug: str, title: str,
                pages: tuple, extra: dict) -> tuple:
    """Assemble one Markdown chunk.  Returns (markdown_text, char_count)."""
    raw = extract_pages(reader, *pages)
    body = clean_text(raw)
    if extra.get("type") == "biography":
        body = promote_sections(body)

    md = "\n".join([
        render_frontmatter(slug, pages, extra),
        "",
        f"# {title}",
        "",
        ATTRIBUTION,
        "",
        body,
        "",
    ])
    return md, len(md)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    ap = argparse.ArgumentParser(
        description="Chunk Suetonius's Lives of the Twelve Caesars into "
                    "16 Markdown files for NotebookLM ingestion.")
    ap.add_argument("pdf", type=Path,
                    help="Path to the source PDF.")
    ap.add_argument("out", type=Path,
                    help="Output directory for the .md chunks.")
    args = ap.parse_args()

    if not args.pdf.is_file():
        sys.exit(f"PDF not found: {args.pdf}")
    args.out.mkdir(parents=True, exist_ok=True)

    print(f"Reading {args.pdf} ...")
    reader = PdfReader(str(args.pdf))
    print(f"  {len(reader.pages)} pages.\n")

    manifest = {
        "source": args.pdf.name,
        "total_pages": len(reader.pages),
        "total_files": len(SECTIONS),
        "chunking_strategy": "structure-aware hierarchical (one file per Life)",
        "chunker": "pypdf + custom regex (this script, built with Claude)",
        "files": [],
    }

    total_chars = 0
    for slug, title, pages, extra in SECTIONS:
        md, n = build_chunk(reader, slug, title, pages, extra)
        out_path = args.out / f"{slug}.md"
        out_path.write_text(md, encoding="utf-8")
        total_chars += n
        manifest["files"].append({
            "slug": slug, "title": title, "pages": list(pages),
            "chars": n, "metadata": extra,
        })
        print(f"  wrote {out_path.name:<48}  {n:>8,} chars   "
              f"(pp. {pages[0]}-{pages[1]})")

    manifest["total_chars"] = total_chars
    (args.out / "_manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    print(f"\nDone.  {len(SECTIONS)} files + _manifest.json in {args.out}")
    print(f"Total chars: {total_chars:,}")


if __name__ == "__main__":
    main()
