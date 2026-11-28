"""Topological ordering helper."""

from app.flows.topology import topological_order


def test_orders_and_is_stable() -> None:
    ordered, unresolved = topological_order(["c", "a", "b"], [("a", "b"), ("b", "c")])
    assert ordered == ["a", "b", "c"]
    assert unresolved == []
    ordered, _ = topological_order(["x", "y", "z"], [])
    assert ordered == ["x", "y", "z"]


def test_reports_cycle_members() -> None:
    ordered, unresolved = topological_order(
        ["a", "b", "c", "d"], [("a", "b"), ("b", "c"), ("c", "b")]
    )
    assert ordered == ["a", "d"]
    assert unresolved == ["b", "c"]


def test_ignores_edges_to_unknown_nodes_and_duplicates() -> None:
    ordered, unresolved = topological_order(["a", "b"], [("a", "b"), ("a", "b"), ("a", "ghost")])
    assert ordered == ["a", "b"]
    assert unresolved == []
