"""Chunking edge cases: empty, short, overlap, boundaries, unicode, offsets, determinism."""

import itertools

import pytest

from app.ingestion.chunking import chunk_text


def _assert_offsets(text: str, chunks) -> None:
    for position, chunk in enumerate(chunks):
        assert chunk.index == position
        assert text[chunk.char_start : chunk.char_end] == chunk.content
        assert chunk.content == chunk.content.strip()
        assert chunk.content


@pytest.mark.parametrize("text", ["", "   ", "\n\n\t  \n"])
def test_empty_or_blank_text_yields_no_chunks(text: str) -> None:
    assert chunk_text(text, 100, 10) == []


def test_text_shorter_than_chunk_size_is_one_chunk() -> None:
    text = "  A short document.  "
    [chunk] = chunk_text(text, 100, 10)
    assert chunk.content == "A short document."
    assert (chunk.char_start, chunk.char_end) == (2, 19)


def test_chunks_respect_size_and_cover_text() -> None:
    words = [f"word{i}" for i in range(500)]
    text = " ".join(words)
    chunks = chunk_text(text, 120, 20)
    _assert_offsets(text, chunks)
    assert all(len(chunk.content) <= 120 for chunk in chunks)
    covered = " ".join(chunk.content for chunk in chunks)
    assert all(word in covered for word in words)
    assert chunks[0].char_start == 0
    assert chunks[-1].char_end == len(text)


def test_overlap_repeats_text_between_neighbours() -> None:
    text = " ".join(f"token{i:03d}" for i in range(200))
    chunks = chunk_text(text, 100, 30)
    for previous, current in itertools.pairwise(chunks):
        assert current.char_start < previous.char_end
        assert current.char_start > previous.char_start
        overlap = text[current.char_start : previous.char_end]
        assert overlap.strip()
        assert not text[current.char_start - 1].isalnum()  # starts at a word boundary


def test_zero_overlap_produces_disjoint_chunks() -> None:
    text = " ".join(f"t{i}" for i in range(300))
    chunks = chunk_text(text, 80, 0)
    for previous, current in itertools.pairwise(chunks):
        assert current.char_start >= previous.char_end


def test_prefers_paragraph_boundaries() -> None:
    paragraph_a = "Alpha sentence one. Alpha sentence two."
    paragraph_b = "Beta sentence one. Beta sentence two."
    text = f"{paragraph_a}\n\n{paragraph_b}"
    chunks = chunk_text(text, len(paragraph_a) + 10, 0)
    assert chunks[0].content == paragraph_a
    assert chunks[1].content == paragraph_b


def test_text_without_boundaries_is_hard_cut() -> None:
    text = "x" * 250
    chunks = chunk_text(text, 100, 10)
    _assert_offsets(text, chunks)
    assert [len(chunk.content) for chunk in chunks] == [100, 100, 70]
    assert chunks[1].char_start == 90


def test_unicode_text_offsets_are_character_based() -> None:
    text = "Grüße aus Köln. 東京は大きい都市です。 Ελληνικά κείμενα εδώ. " * 20
    chunks = chunk_text(text, 60, 15)
    _assert_offsets(text, chunks)
    assert all(len(chunk.content) <= 60 for chunk in chunks)


def test_chunking_is_deterministic() -> None:
    text = "Lorem ipsum dolor sit amet. " * 100
    assert chunk_text(text, 150, 40) == chunk_text(text, 150, 40)


@pytest.mark.parametrize(("size", "overlap"), [(0, 0), (100, 100), (100, 150), (100, -1)])
def test_invalid_parameters_rejected(size: int, overlap: int) -> None:
    with pytest.raises(ValueError, match="chunk_"):
        chunk_text("text", size, overlap)
