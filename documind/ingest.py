"""Ingestion pipeline: file bytes -> clean page texts -> page-aware chunks.

Every chunk stays inside one page, so a citation can always name an exact page number.
"""

from __future__ import annotations

import io
import re
from collections import Counter
from dataclasses import dataclass

from .text import split_sentences

SUPPORTED_TYPES = {".pdf": "pdf", ".txt": "text", ".md": "text"}


class IngestError(Exception):
    """The file could not be turned into text (bad PDF, scanned images only, too large...)."""


@dataclass
class Chunk:
    page: int  # 1-based
    ordinal: int  # position within the document
    text: str
    start: int  # character offsets inside the cleaned page text
    end: int


def extract_pages(data: bytes, kind: str, max_pages: int) -> list[str]:
    if kind == "pdf":
        return _pdf_pages(data, max_pages)
    if kind == "text":
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            text = data.decode("latin-1")
        # Plain text has no pages: form-feeds split pages if present, otherwise ~3,000 characters a page.
        parts = text.split("\f") if "\f" in text else _split_fixed(text, 3000)
        if len(parts) > max_pages:
            raise IngestError(f"document has more than {max_pages} pages")
        return parts
    raise IngestError(f"unsupported file type: {kind}")


def _split_fixed(text: str, size: int) -> list[str]:
    paras = re.split(r"\n\s*\n", text)
    pages, cur = [], ""
    for p in paras:
        if cur and len(cur) + len(p) > size:
            pages.append(cur)
            cur = ""
        cur = f"{cur}\n\n{p}" if cur else p
    if cur or not pages:
        pages.append(cur)
    return pages


def _pdf_pages(data: bytes, max_pages: int) -> list[str]:
    from pypdf import PdfReader
    from pypdf.errors import PyPdfError

    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise IngestError("encrypted PDFs are not supported")
        if len(reader.pages) > max_pages:
            raise IngestError(f"PDF has {len(reader.pages)} pages; the limit is {max_pages}")
        return [(page.extract_text() or "") for page in reader.pages]
    except IngestError:
        raise
    except (PyPdfError, ValueError, KeyError, TypeError) as exc:
        raise IngestError(f"could not read PDF: {exc.__class__.__name__}") from exc


def _shape(line: str) -> str:
    return re.sub(r"\d+", "#", line.strip().lower())


def clean_pages(pages: list[str]) -> list[str]:
    """Remove running headers/footers, re-join wrapped lines and hyphenated words."""
    split = [[ln.strip() for ln in p.splitlines()] for p in pages]
    boilerplate: set[str] = set()
    if len(pages) >= 3:
        # A line (digits ignored) that shows up on most pages is a header or footer ("Title | page 3").
        counts = Counter(s for lines in split for s in {_shape(ln) for ln in lines if ln})
        boilerplate = {s for s, c in counts.items() if c >= max(3, int(0.6 * len(pages)))}
    out = []
    for lines in split:
        kept = [ln for ln in lines if ln and _shape(ln) not in boilerplate]
        text = ""
        for ln in kept:
            if not text:
                text = ln
            elif text.endswith("-") and ln[:1].islower():
                text = text[:-1] + ln  # de-hyphenate
            elif re.search(r"[.!?:]$", text) and (len(ln) < 60 and not ln.endswith(".")):
                text += "\n" + ln  # heading on its own line
            elif len(text.rsplit("\n", 1)[-1]) < 60 and not re.search(r"[.!?,;]$", text):
                text += "\n" + ln  # previous line was a heading
            else:
                text += " " + ln
        out.append(re.sub(r"[ \t]+", " ", text).strip())
    return out


def chunk_pages(pages: list[str], target_words: int = 90, overlap_sentences: int = 1) -> list[Chunk]:
    """Greedy sentence packing per page: ~target_words per chunk, overlapping by N sentences."""
    chunks: list[Chunk] = []
    for page_no, page_text in enumerate(pages, start=1):
        units = _sentence_spans(page_text)
        i = 0
        while i < len(units):
            j, n_words = i, 0
            while j < len(units) and (n_words < target_words or j == i):
                n_words += len(units[j][2].split())
                j += 1
            start, end = units[i][0], units[j - 1][1]
            chunks.append(Chunk(page_no, len(chunks), page_text[start:end], start, end))
            if j >= len(units):
                break
            i = max(i + 1, j - overlap_sentences)
    return chunks


def _sentence_spans(text: str) -> list[tuple[int, int, str]]:
    """(start, end, sentence) spans inside text; headings count as their own short sentence."""
    spans: list[tuple[int, int, str]] = []
    pos = 0
    for block in text.split("\n"):
        offset = text.find(block, pos)
        pos = offset + len(block)
        cursor = offset
        for sent in split_sentences(block):
            s = text.find(sent[:20], cursor)
            if s < 0:
                s = cursor
            e = min(len(text), s + len(sent))
            # split_sentences collapses whitespace, so re-anchor on the original text when lengths differ.
            spans.append((s, e, text[s:e]))
            cursor = e
    return [sp for sp in spans if sp[2].strip()]
