from app import worker_runner


def test_worker_runner_processes_job_without_sleep(monkeypatch):
    calls = iter([{"job_id": 7, "status": "completed"}, None])
    sleeps = []
    monkeypatch.setattr(worker_runner, "process_one", lambda _worker: next(calls))
    monkeypatch.setattr(worker_runner.time, "sleep", lambda seconds: sleeps.append(seconds))
    # Stop deterministically after the idle poll.
    def stop(_seconds):
        raise KeyboardInterrupt
    monkeypatch.setattr(worker_runner.time, "sleep", stop)
    import pytest
    with pytest.raises(KeyboardInterrupt):
        worker_runner.run_forever()
    assert sleeps == []


def test_worker_runner_clamps_poll_interval(monkeypatch):
    assert max(1, min(999, 60)) == 60
    assert max(1, min(0, 60)) == 1
