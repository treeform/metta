from __future__ import annotations

import asyncio
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import anyio
import pytest
from mcp.client.session import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

from scripts import google_doc_comments_auth as auth
from scripts import google_doc_comments_common as common
from scripts import google_doc_comments_mcp as mcp

REPO_ROOT = Path(__file__).resolve().parents[3]


def _write_token(path: Path, scopes: list[str]) -> None:
    path.write_text(
        json.dumps(
            {
                "token": "token-value",
                "refresh_token": "refresh-token",
                "token_uri": "https://oauth2.googleapis.com/token",
                "client_id": "client-id",
                "client_secret": "client-secret",
                "scopes": scopes,
                "account": "",
                "universe_domain": "googleapis.com",
                "type": "authorized_user",
            }
        )
    )


def test_parse_file_id_accepts_doc_url_and_raw_id() -> None:
    file_id = "1MfhhIPjyNxDjDwrevYSIUT6Q0NOGWOOAAaSBorwYYW0"

    assert mcp.parse_file_id(f"https://docs.google.com/document/d/{file_id}/edit?tab=t.0") == file_id
    assert mcp.parse_file_id(f"https://docs.google.com/document/u/0/d/{file_id}/edit?tab=t.0") == file_id
    assert mcp.parse_file_id(file_id) == file_id


def test_parse_file_id_rejects_empty_input() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        mcp.parse_file_id("   ")


def test_requested_scopes_preserves_existing_scopes(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("GDOCS_AUTH_DIR", str(tmp_path))
    _write_token(tmp_path / "token.json", ["https://www.googleapis.com/auth/documents"])

    assert auth.requested_scopes() == [
        "https://www.googleapis.com/auth/documents",
        "https://www.googleapis.com/auth/drive.readonly",
    ]


def test_auth_status_reports_required_scope(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("GDOCS_AUTH_DIR", str(tmp_path))
    (tmp_path / "client_secret.json").write_text("{}")
    _write_token(tmp_path / "token.json", [common.DRIVE_READONLY_SCOPE])

    status = mcp.auth_status(mcp.auth_paths())

    assert status["client_secret_exists"] is True
    assert status["token_exists"] is True
    assert status["has_required_scope"] is True
    assert status["granted_scopes"] == [common.DRIVE_READONLY_SCOPE]


def test_auth_script_supports_help_when_run_directly() -> None:
    result = subprocess.run(
        [sys.executable, str(REPO_ROOT / "scripts/google_doc_comments_auth.py"), "--help"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert "Authorize Google Drive comment access for Codex." in result.stdout


def test_mcp_script_initializes_when_run_directly() -> None:
    async def initialize_server() -> str:
        params = StdioServerParameters(
            command=sys.executable,
            args=[str(REPO_ROOT / "scripts/google_doc_comments_mcp.py")],
            cwd=REPO_ROOT,
        )
        async with stdio_client(params) as (read_stream, write_stream):
            async with ClientSession(read_stream, write_stream) as session:
                result = await session.initialize()
                return result.serverInfo.name

    assert anyio.run(initialize_server) == mcp.SERVER_NAME


def test_fetch_comments_filters_resolved_threads(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_credentials = SimpleNamespace(scopes=[common.DRIVE_READONLY_SCOPE], token="token")
    seen_requests: list[tuple[str, dict[str, str]]] = []
    responses = iter(
        [
            {
                "id": "file-1",
                "name": "Doc Name",
                "mimeType": "application/vnd.google-apps.document",
                "webViewLink": "https://docs.google.com/document/d/file-1/edit",
            },
            {
                "comments": [
                    {
                        "id": "comment-1",
                        "author": {"displayName": "Author One"},
                        "content": "keep me",
                        "resolved": False,
                        "replies": [],
                    },
                    {
                        "id": "comment-2",
                        "author": {"displayName": "Author Two"},
                        "content": "drop me",
                        "resolved": True,
                        "replies": [],
                    },
                ],
                "nextPageToken": "page-2",
            },
            {
                "comments": [
                    {
                        "id": "comment-3",
                        "author": {"displayName": "Author Three"},
                        "content": "keep me too",
                        "resolved": False,
                        "replies": [],
                    }
                ]
            },
        ]
    )

    monkeypatch.setattr(mcp, "load_credentials", lambda paths: fake_credentials)

    async def fake_google_request(
        credentials: object,
        path: str,
        params: dict[str, str],
    ) -> dict[str, object]:
        seen_requests.append((path, params))
        return next(responses)

    monkeypatch.setattr(mcp, "_google_request", fake_google_request)

    payload = asyncio.run(
        mcp.fetch_comments(
            document_url_or_id="file-1",
            include_resolved=False,
            include_deleted=False,
            page_size=20,
            paths=mcp.AuthPaths(client_secret_path=Path("client_secret.json"), token_path=Path("token.json")),
        )
    )

    assert payload["comment_count"] == 2
    assert payload["comments"][0]["id"] == "comment-1"
    assert payload["comments"][1]["id"] == "comment-3"
    assert payload["next_page_token"] is None
    assert seen_requests == [
        ("/drive/v3/files/file-1", {"fields": "id,name,mimeType,webViewLink"}),
        (
            "/drive/v3/files/file-1/comments",
            {
                "fields": mcp.COMMENTS_FIELDS,
                "includeDeleted": "false",
                "pageSize": "20",
            },
        ),
        (
            "/drive/v3/files/file-1/comments",
            {
                "fields": mcp.COMMENTS_FIELDS,
                "includeDeleted": "false",
                "pageSize": "20",
                "pageToken": "page-2",
            },
        ),
    ]
