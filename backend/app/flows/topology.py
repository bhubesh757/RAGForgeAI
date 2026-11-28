"""Deterministic topological ordering for flow graphs (shared by validation and compiler)."""

from collections.abc import Iterable, Sequence


def topological_order(
    node_ids: Sequence[str], edges: Iterable[tuple[str, str]]
) -> tuple[list[str], list[str]]:
    """Kahn's algorithm, stable with respect to ``node_ids`` order.

    Returns ``(ordered, unresolved)``; ``unresolved`` is non-empty when the graph has a
    cycle and contains the nodes on (or downstream of) a cycle.
    """
    position = {node_id: index for index, node_id in enumerate(node_ids)}
    successors: dict[str, set[str]] = {node_id: set() for node_id in node_ids}
    indegree = dict.fromkeys(node_ids, 0)
    for source, target in edges:
        if source in successors and target in indegree and target not in successors[source]:
            successors[source].add(target)
            indegree[target] += 1
    ready = sorted((n for n, d in indegree.items() if d == 0), key=position.__getitem__)
    ordered: list[str] = []
    while ready:
        node_id = ready.pop(0)
        ordered.append(node_id)
        for successor in sorted(successors[node_id], key=position.__getitem__):
            indegree[successor] -= 1
            if indegree[successor] == 0:
                ready.append(successor)
        ready.sort(key=position.__getitem__)
    done = set(ordered)
    return ordered, [node_id for node_id in node_ids if node_id not in done]
