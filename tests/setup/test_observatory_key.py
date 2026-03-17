from __future__ import annotations

import pytest

from cogames.token_storage import TokenKind
from metta.app_backend.clients.base_client import NotAuthenticatedError
from metta.setup.components.observatory_auth import do_interactive_login_for_observatory_token
from metta.setup.components.observatory_key import ObservatoryKeyLocalSetup, ObservatoryKeySetup


@pytest.mark.setup
def test_observatory_install_skips_login_in_noninteractive_mode(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    setup = ObservatoryKeySetup()

    monkeypatch.setattr(
        "metta.setup.components.observatory_key.do_interactive_login_for_observatory_token",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("run_login should not be called")),
    )

    setup.install(non_interactive=True)

    output = capsys.readouterr().out
    assert "Skipping Observatory interactive login in non-interactive/test/CI environment." in output


@pytest.mark.setup
def test_observatory_login_non_tty_prints_manual_command(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr("sys.stdin.isatty", lambda: False)
    monkeypatch.setattr(
        "metta.setup.components.observatory_auth.has_saved_token",
        lambda **_: False,
    )
    monkeypatch.setattr(
        "metta.setup.components.observatory_auth.do_interactive_login_for_token",
        lambda **_: (_ for _ in ()).throw(AssertionError("interactive token login should not be called")),
    )

    assert (
        do_interactive_login_for_observatory_token(
            login_server="https://softmax.com/api",
            observatory_server="https://api.observatory.softmax-research.net",
        )
        is False
    )

    output = capsys.readouterr().out
    assert "Interactive login requires a TTY." in output
    assert (
        "uv run python devops/observatory_login.py https://softmax.com/api https://api.observatory.softmax-research.net"
    ) in output


@pytest.mark.setup
def test_observatory_local_install_saves_debug_token_without_browser(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    setup = ObservatoryKeyLocalSetup()
    saved: list[tuple[str, str]] = []

    monkeypatch.setattr(
        "metta.setup.components.observatory_key.save_token",
        lambda *, token_kind, token, server: saved.append((token_kind, token, server)),
    )
    monkeypatch.setattr(
        "metta.setup.components.observatory_key.do_interactive_login_for_observatory_token",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("run_login should not be called")),
    )
    monkeypatch.setattr(ObservatoryKeyLocalSetup, "check_connected_as", lambda self: "local-dev-user@example.com")

    setup.install(force=True)

    assert saved == [(TokenKind.OBSERVATORY, "local-dev-user@example.com", "http://localhost:8000")]
    output = capsys.readouterr().out
    assert "Installing local Observatory debug token for http://localhost:8000..." in output
    assert "Observatory auth configured for http://localhost:8000" in output


@pytest.mark.setup
def test_observatory_local_check_connected_as_returns_debug_user(monkeypatch: pytest.MonkeyPatch) -> None:
    setup = ObservatoryKeyLocalSetup()

    monkeypatch.setattr(
        "metta.setup.components.observatory_key.StatsClient.create",
        lambda _server: object(),
    )

    assert setup.check_connected_as() == "local-dev-user@example.com"


@pytest.mark.setup
def test_observatory_check_connected_as_returns_authenticated_email(monkeypatch: pytest.MonkeyPatch) -> None:
    setup = ObservatoryKeySetup()

    class FakeClient:
        def __enter__(self) -> "FakeClient":
            return self

        def __exit__(self, exc_type, exc_val, exc_tb) -> None:
            _ = (exc_type, exc_val, exc_tb)

        def _validate_authenticated(self) -> str:
            return "yatharth@softmax.com"

    monkeypatch.setattr(
        "metta.setup.components.observatory_key.BaseAppBackendClient",
        lambda _server: FakeClient(),
    )

    assert setup.check_connected_as() == "yatharth@softmax.com"


@pytest.mark.setup
def test_observatory_local_check_connected_as_returns_none_when_not_authenticated(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    setup = ObservatoryKeyLocalSetup()

    def raise_not_authenticated(_server: str) -> object:
        raise NotAuthenticatedError("no token")

    monkeypatch.setattr(
        "metta.setup.components.observatory_key.StatsClient.create",
        raise_not_authenticated,
    )

    assert setup.check_connected_as() is None
