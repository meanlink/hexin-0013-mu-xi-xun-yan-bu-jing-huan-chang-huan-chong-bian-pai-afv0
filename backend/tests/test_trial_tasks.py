"""Worker task path: preparing a trial session estimates every signature."""

from domain import tasks, trial_repo


def _mark_ready(conn):
    conn.ready = True
    return {"state": "ready"}


class FakeConn:
    def __init__(self, history):
        self.history = history
        self.updated = []
        self.ready = False
        self.session = {
            "session_id": "11111111-1111-1111-1111-111111111111",
            "venue_class": "blackbox",
        }
        self.moves = [
            {"session_id": self.session["session_id"], "signature_id": "SIG-A",
             "panels": 4, "crew": 3, "crossing_m": 10, "hold_seconds": 2},
            {"session_id": self.session["session_id"], "signature_id": "SIG-A",
             "panels": 4, "crew": 3, "crossing_m": 10, "hold_seconds": 2},
            {"session_id": self.session["session_id"], "signature_id": "SIG-B",
             "panels": 8, "crew": 5, "crossing_m": 20, "hold_seconds": 4},
        ]

    def execute(self, sql, params=None):
        text = " ".join(sql.split())
        if text.startswith("SELECT * FROM changeover_samples"):
            class _Rows:
                def fetchall(self_inner):
                    return list(self.history)
            return _Rows()
        if text.startswith("UPDATE trial_sessions SET state = 'ready'"):
            self.ready = True
            class _Done:
                def fetchone(self_inner):
                    return {"state": "ready"}
            return _Done()
        raise AssertionError(f"unexpected SQL: {text}")


def test_prepare_trial_estimates_each_signature_once(monkeypatch):
    history = [{"panels": 1, "crew": 2, "crossing_m": 1, "hold_seconds": 0,
                "elapsed_seconds": 30}]
    conn = FakeConn(history)
    calls = []

    def fake_estimate(move, rows):
        calls.append(move["signature_id"])
        if move["signature_id"] == "SIG-A":
            return {"p50_seconds": 30, "p90_seconds": 42, "estimate_reason": None}
        return {"p50_seconds": None, "p90_seconds": None,
                "estimate_reason": "only 0 same-workload timings; 6 required"}

    monkeypatch.setattr(tasks, "estimate_signature", fake_estimate)
    monkeypatch.setattr(trial_repo, "get_session",
                        lambda c, sid: conn.session if sid == conn.session["session_id"] else None)
    monkeypatch.setattr(trial_repo, "list_moves", lambda c, sid: list(conn.moves))
    monkeypatch.setattr(
        trial_repo, "update_estimate",
        lambda c, sid, signature_id, estimate: conn.updated.append((signature_id, estimate)),
    )
    monkeypatch.setattr(trial_repo, "mark_session_ready",
                        lambda c, sid: _mark_ready(conn))

    result = tasks.run(conn, tasks.PREPARE_TRIAL_SESSION,
                       {"session_id": conn.session["session_id"]})

    # SIG-A appears on two cues but is fitted once; SIG-B once.
    assert calls == ["SIG-A", "SIG-B"]
    assert [sig for sig, _ in conn.updated] == ["SIG-A", "SIG-B"]
    assert conn.ready is True
    assert result["moves"] == 3
    assert result["estimable_signatures"] == 1
    assert result["unestimable_signatures"] == 1


def test_unknown_task_kind_is_rejected():
    import pytest
    from core.errors import DomainError
    with pytest.raises(DomainError) as exc:
        tasks.run(FakeConn([]), "nope", {})
    assert exc.value.status == 422
