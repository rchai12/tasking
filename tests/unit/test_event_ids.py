"""Phase 7c: calendar event ids come from their own source.

Reminder retry keys stay on `ids.new_id`. Event ids come from `ids.new_event_id`, so a test
that replaces `new_id` with a finite list keeps working when a task change also queues.

The new name does not exist yet, so the test reaches it inside its body and carries the marker.
"""

import pytest

from docket import domain, ids

MARK = "Phase 7c given test: remove this marker"


@pytest.mark.xfail(strict=True, reason=MARK)
def test_new_event_id_is_valid_and_independent_of_new_id(monkeypatch: pytest.MonkeyPatch) -> None:
    from docket.ids import new_event_id

    monkeypatch.setattr(ids, "new_id", lambda: "ffff")
    first = new_event_id()
    second = new_event_id()
    assert first != "ffff"
    assert second != "ffff"
    assert first != second
    assert len(first) == 32
    assert first == first.lower()
    assert domain.valid_event_id(first) is True
    assert domain.valid_event_id(second) is True
    assert ids.new_id() == "ffff"
