"""Citation extraction from ``[n]`` markers."""

from app.rag.citations import extract_citations
from app.rag.prompt_builder import build_sources
from tests.rag.factories import make_retrieval


def test_citations_map_markers_to_sources_in_first_use_order() -> None:
    sources = build_sources(make_retrieval("a", "b", "c"))
    cited = extract_citations("B is true [2]. A too [1][2]. Grouped [3, 1].", sources)
    assert [source.label for source in cited] == [2, 1, 3]
    assert cited[0].chunk_id == sources[1].chunk_id


def test_unknown_labels_and_non_markers_ignored() -> None:
    sources = build_sources(make_retrieval("a"))
    assert extract_citations("See [7] and [x] and [1.5] and array[0]", sources) == []
    assert extract_citations("No citations here", sources) == []


def test_no_sources_means_no_citations() -> None:
    assert extract_citations("Claim [1]", []) == []
