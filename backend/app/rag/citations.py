"""Maps ``[n]`` citation markers in an answer back to the numbered prompt sources."""

import re

from app.nodes.values import CitationSource

_CITATION_GROUP = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")
_LABEL_SEPARATOR = ","


def extract_citations(answer: str, sources: list[CitationSource]) -> list[CitationSource]:
    """Return the sources cited in ``answer`` in order of first citation.

    Supports ``[1]`` and grouped ``[1, 3]`` markers; labels without a matching source
    (hallucinated numbers) are ignored, and each source appears at most once.
    """
    by_label = {source.label: source for source in sources}
    cited: list[CitationSource] = []
    seen: set[int] = set()
    for match in _CITATION_GROUP.finditer(answer):
        for raw_label in match.group(1).split(_LABEL_SEPARATOR):
            label = int(raw_label)
            if label in by_label and label not in seen:
                seen.add(label)
                cited.append(by_label[label])
    return cited
