from pathlib import Path

import pytest

from documind.ingest import IngestError, chunk_pages, clean_pages, extract_pages
from documind.text import split_sentences, stem, tokenize

SAMPLE = Path(__file__).resolve().parent.parent / "documind" / "samples" / "docs" / "helios-sla.pdf"


def test_tokenize_drops_stop_words_and_stems():
    assert tokenize("The leaders were voting for the elected candidates") == ["lead", "vot", "elect", "candidat"]


@pytest.mark.parametrize("a,b", [("vote", "voted"), ("split", "splitting"), ("approve", "approval"),
                                 ("entry", "entries"), ("reimburse", "reimbursed")])
def test_stemmer_conflates_variants(a, b):
    assert stem(a) == stem(b)


def test_numbers_stay_whole():
    assert "99.95" in tokenize("uptime of 99.95% per month")
    assert tokenize("below 95.0%") == tokenize("below 95%")


def test_split_sentences_treats_lines_as_boundaries():
    assert split_sentences("Sick leave\nEmployees get 12 days. A note is needed.") == [
        "Sick leave", "Employees get 12 days.", "A note is needed."]


def test_clean_pages_removes_running_footer_and_dehyphenates():
    bodies = ["Alpha has a hyph-\nenated word.", "Bravo text.", "Charlie text.", "Delta text."]
    pages = [f"{body}\nAcme Report | page {i}" for i, body in enumerate(bodies, start=1)]
    cleaned = clean_pages(pages)
    assert all("Acme Report" not in p for p in cleaned)
    assert "hyphenated word." in cleaned[0]


def test_pdf_extraction_keeps_pages():
    pages = clean_pages(extract_pages(SAMPLE.read_bytes(), "pdf", 50))
    assert len(pages) == 4
    assert "99.95%" in pages[1] and "99.95%" not in pages[0]


def test_chunks_never_cross_pages_and_offsets_match():
    pages = clean_pages(extract_pages(SAMPLE.read_bytes(), "pdf", 50))
    chunks = chunk_pages(pages, target_words=60, overlap_sentences=1)
    assert len(chunks) > len(pages)
    for c in chunks:
        assert pages[c.page - 1][c.start:c.end] == c.text
        assert len(c.text.split()) <= 140


def test_chunk_overlap_repeats_one_sentence():
    page = " ".join(f"Sentence number {i} has some words in it." for i in range(30))
    chunks = chunk_pages([page], target_words=40, overlap_sentences=1)
    first_last = split_sentences(chunks[0].text)[-1]
    assert split_sentences(chunks[1].text)[0] == first_last


def test_plain_text_pages_split_on_form_feed():
    assert extract_pages(b"one\fTwo", "text", 10) == ["one", "Two"]


def test_bad_pdf_raises_ingest_error():
    with pytest.raises(IngestError):
        extract_pages(b"%PDF-1.4 this is not really a pdf", "pdf", 10)


def test_page_limit():
    with pytest.raises(IngestError):
        extract_pages(SAMPLE.read_bytes(), "pdf", 2)
