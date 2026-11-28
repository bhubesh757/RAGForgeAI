"""Run input checks performed before a run is queued."""

from app.runtime.runs import run_input_issues
from tests.runtime.fixtures import unit_registry
from tests.runtime.graphs import graph, linear, node


def test_inputs_must_target_input_nodes_and_cover_them() -> None:
    flow = linear()
    assert run_input_issues(flow, {"in": "x"}, unit_registry()) == []
    codes = {i.code for i in run_input_issues(flow, {"bogus": "x"}, unit_registry())}
    assert codes == {"unknown_run_input", "missing_run_input"}


def test_default_value_satisfies_input() -> None:
    flow = graph([node("in", "core.input", default_value="d")], [])
    assert run_input_issues(flow, {}, unit_registry()) == []
