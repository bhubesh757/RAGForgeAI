"""SSE resume-point and encoding helpers."""

import uuid
from datetime import UTC, datetime

from app.runs.stream import resolve_resume_point, to_sse
from app.runtime.events import RunEvent, RunEventType


def test_last_event_id_wins_over_after() -> None:
    assert resolve_resume_point("7", 3) == 7
    assert resolve_resume_point(None, 3) == 3
    assert resolve_resume_point("garbage", 3) == 3
    assert resolve_resume_point(None, None) == 0


def test_sse_encoding_uses_sequence_and_type() -> None:
    event = RunEvent(
        run_id=uuid.uuid4(), sequence=4, timestamp=datetime.now(UTC), type=RunEventType.NODE_LOG
    )
    encoded = to_sse(event).encode().decode()
    assert "id: 4" in encoded
    assert "event: node.log" in encoded
    assert '"sequence":4' in encoded
