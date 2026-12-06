from app import worker_runner


def test_worker_runner_processes_job_then_waits_when_idle(monkeypatch):
    calls = iter([{"job_id": 7, "status": "completed"}, None])
    monkeypatch.setattr(worker_runner, "process_one", lambda _worker: next(calls))
    sleeps = []
    def stop(seconds):
        sleeps.append(seconds)
        raise KeyboardInterrupt
    monkeypatch.setattr(worker_runner.time, "sleep", stop)
    import pytest
    with pytest.raises(KeyboardInterrupt):
        worker_runner.run_forever()
    assert sleeps == [5]


def test_poll_interval_is_bounded():
    assert worker_runner.poll_interval("0") == 1
    assert worker_runner.poll_interval("17") == 17
    assert worker_runner.poll_interval("999") == 60


def test_worker_runner_backs_off_after_failure(monkeypatch):
    attempts = {"count": 0}
    def fail_once(_worker):
        attempts["count"] += 1
        if attempts["count"] == 1:
            raise RuntimeError("provider response must not be logged")
        return None
    monkeypatch.setattr(worker_runner, "process_one", fail_once)
    sleeps = []
    def stop(seconds):
        sleeps.append(seconds)
        raise KeyboardInterrupt
    monkeypatch.setattr(worker_runner.time, "sleep", stop)
    import pytest
    with pytest.raises(KeyboardInterrupt):
        worker_runner.run_forever()
    assert attempts["count"] == 1
    assert sleeps == [5]
