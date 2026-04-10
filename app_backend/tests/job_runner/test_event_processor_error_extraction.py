from metta.app_backend.job_runner.event_processor import _extract_policy_server_error, _extract_python_traceback


def test_extract_python_traceback_keeps_connection_closed_error_line() -> None:
    lines = [
        "INFO starting runner",
        "Traceback (most recent call last):",
        '  File "/runner.py", line 10, in <module>',
        "    main()",
        '  File "/runner.py", line 8, in main',
        "    raise RuntimeError('boom')",
        "websockets.exceptions.ConnectionClosedError: received 1011 (internal error); then sent 1011 (internal error)",
    ]

    error = _extract_python_traceback(lines)

    assert error is not None
    assert "ConnectionClosedError" in error
    assert "1011" in error


def test_extract_python_traceback_keeps_exception_group_line() -> None:
    lines = [
        "INFO starting runner",
        "Traceback (most recent call last):",
        '  File "/runner.py", line 10, in <module>',
        "    main()",
        '  File "/runner.py", line 8, in main',
        "    raise ExceptionGroup('boom', [ValueError('x')])",
        "ExceptionGroup: unhandled errors in a TaskGroup (1 sub-exception)",
    ]

    error = _extract_python_traceback(lines)

    assert error is not None
    assert "ExceptionGroup" in error
    assert "TaskGroup" in error


def test_extract_policy_server_error_finds_websocket_1011_context() -> None:
    lines = [
        "INFO launching episode subprocess",
        "INFO Sending prepare policy request",
        "websockets.exceptions.ConnectionClosedError: received 1011 (internal error); then sent 1011 (internal error)",
        "INFO tearing down policy servers",
    ]

    error = _extract_policy_server_error(lines)

    assert error is not None
    assert "ConnectionClosedError" in error
    assert "1011" in error
