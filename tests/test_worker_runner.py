from app import worker_runner


def test_poll_interval_is_bounded():
    assert worker_runner.poll_interval("0") == 1
    assert worker_runner.poll_interval("17") == 17
    assert worker_runner.poll_interval("999") == 60


def test_run_loop_processes_job_then_waits_when_idle():
    import threading

    stop = threading.Event()
    calls = []
    waits = []

    def process(_worker):
        calls.append(True)
        return {"job_id": 7, "status": "completed"} if len(calls) == 1 else None

    def wait(seconds):
        waits.append(seconds)
        stop.set()
        return True

    stop.wait = wait
    worker_runner.run_loop(stop, process=process, idle_seconds=5)
    assert len(calls) == 2
    assert waits == [5]


def test_run_loop_backs_off_after_failure_without_logging_error_text():
    import threading

    stop = threading.Event()
    calls = []
    waits = []

    def process(_worker):
        calls.append(True)
        raise RuntimeError("secret-bearing provider response")

    def wait(seconds):
        waits.append(seconds)
        stop.set()
        return True

    stop.wait = wait
    worker_runner.run_loop(stop, process=process, idle_seconds=3)
    assert len(calls) == 1
    assert waits == [3]


def test_run_loop_stops_cleanly_when_event_is_set():
    import threading

    stop = threading.Event()
    calls = []

    def process(_worker):
        calls.append(True)
        stop.set()
        return None

    worker_runner.run_loop(stop, process=process, idle_seconds=1)
    assert len(calls) == 1


def test_poll_interval_falls_back_for_malformed_configuration():
    assert worker_runner.poll_interval("not-a-number") == 5
    assert worker_runner.poll_interval("") == 5


def test_run_loop_clamps_explicit_idle_override():
    import threading

    stop = threading.Event()
    waits = []

    def process(_worker):
        return None

    def wait(seconds):
        waits.append(seconds)
        stop.set()
        return True

    stop.wait = wait
    worker_runner.run_loop(stop, process=process, idle_seconds=-20)
    assert waits == [1]
