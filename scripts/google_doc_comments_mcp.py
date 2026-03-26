from __future__ import annotations

import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import asyncio
import json
import logging
import os
import re
from typing import Any, Dict, List, cast

import httpx
import mcp.types as types
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from mcp.server import Server
from mcp.server.stdio import stdio_server

from scripts.google_doc_comments_common import DRIVE_READONLY_SCOPE, AuthPaths, auth_paths

SERVER_NAME = "google-doc-comments"
AUTH_RESOURCE_URI = "google-doc-comments://auth-status"
DOC_URL_RE = re.compile(r"/document(?:/u/\d+)?/d/([a-zA-Z0-9_-]+)")
GOOGLE_DRIVE_API_BASE_URL = os.environ.get("GDOCS_API_BASE_URL", "https://content.googleapis.com")
COMMENTS_FIELDS = (
    "comments("
    "id,author(displayName),content,htmlContent,quotedFileContent,"
    "createdTime,modifiedTime,resolved,deleted,anchor,"
    "replies(author(displayName),content,htmlContent,createdTime,modifiedTime,deleted,action)"
    "),nextPageToken"
)


class ServerContext:
    def __init__(self, auth_paths: AuthPaths) -> None:
        self.auth_paths = auth_paths


def parse_file_id(doc_url_or_id: str) -> str:
    candidate = doc_url_or_id.strip()
    match = DOC_URL_RE.search(candidate)
    if match is not None:
        return match.group(1)
    if not candidate:
        raise ValueError("Document URL or file ID must be non-empty.")
    return candidate


def _save_credentials(token_path: Path, credentials: Credentials) -> None:
    token_path.parent.mkdir(parents=True, exist_ok=True)
    token_path.write_text(credentials.to_json())


def load_credentials(paths: AuthPaths) -> Credentials:
    if not paths.token_path.exists():
        raise FileNotFoundError(
            f"Missing token file at {paths.token_path}. Run scripts/google_doc_comments_auth.py first."
        )
    credentials = Credentials.from_authorized_user_file(str(paths.token_path))
    scopes = credentials.scopes or []
    if DRIVE_READONLY_SCOPE not in scopes:
        raise PermissionError(
            "Google token is missing https://www.googleapis.com/auth/drive.readonly. "
            "Run scripts/google_doc_comments_auth.py to upgrade the token."
        )
    if credentials.expired and credentials.refresh_token:
        credentials.refresh(Request())
        _save_credentials(paths.token_path, credentials)
    return credentials


def _auth_headers(credentials: Credentials) -> Dict[str, str]:
    if credentials.token is None:
        raise PermissionError("Google credentials do not contain an access token.")
    return {"Authorization": f"Bearer {credentials.token}"}


async def _google_request(credentials: Credentials, path: str, params: Dict[str, Any]) -> Dict[str, Any]:
    async with httpx.AsyncClient() as client:
        response = await client.get(
            f"{GOOGLE_DRIVE_API_BASE_URL}{path}",
            headers=_auth_headers(credentials),
            params=params,
            timeout=20.0,
        )
    try:
        response.raise_for_status()
    except httpx.HTTPStatusError as error:
        request = error.request
        message = f"{error.response.status_code} for {request.method} {request.url}: {error.response.text}"
        raise RuntimeError(message) from error
    return response.json()


def comment_payload(comment: Dict[str, Any]) -> Dict[str, Any]:
    replies = [
        {
            "author": reply.get("author", {}).get("displayName"),
            "content": reply.get("content"),
            "html_content": reply.get("htmlContent"),
            "created_time": reply.get("createdTime"),
            "modified_time": reply.get("modifiedTime"),
            "deleted": reply.get("deleted", False),
            "action": reply.get("action"),
        }
        for reply in comment.get("replies", [])
    ]
    return {
        "id": comment.get("id"),
        "author": comment.get("author", {}).get("displayName"),
        "content": comment.get("content"),
        "html_content": comment.get("htmlContent"),
        "quoted_file_content": comment.get("quotedFileContent"),
        "created_time": comment.get("createdTime"),
        "modified_time": comment.get("modifiedTime"),
        "resolved": comment.get("resolved", False),
        "deleted": comment.get("deleted", False),
        "anchor": comment.get("anchor"),
        "replies": replies,
    }


async def fetch_comments(
    document_url_or_id: str,
    include_resolved: bool,
    include_deleted: bool,
    page_size: int,
    paths: AuthPaths,
) -> Dict[str, Any]:
    file_id = parse_file_id(document_url_or_id)
    credentials = await asyncio.to_thread(load_credentials, paths)
    metadata = await _google_request(
        credentials,
        f"/drive/v3/files/{file_id}",
        {"fields": "id,name,mimeType,webViewLink"},
    )
    comments: List[Dict[str, Any]] = []
    next_page_token: str | None = None
    while True:
        params = {
            "fields": COMMENTS_FIELDS,
            "includeDeleted": str(include_deleted).lower(),
            "pageSize": str(page_size),
        }
        if next_page_token is not None:
            params["pageToken"] = next_page_token
        response = await _google_request(
            credentials,
            f"/drive/v3/files/{file_id}/comments",
            params,
        )
        comments.extend(comment_payload(comment) for comment in response.get("comments", []))
        next_page_token = response.get("nextPageToken")
        if next_page_token is None:
            break
    if not include_resolved:
        comments = [comment for comment in comments if not comment["resolved"]]
    return {
        "document": {
            "id": metadata["id"],
            "name": metadata["name"],
            "mime_type": metadata["mimeType"],
            "web_view_link": metadata["webViewLink"],
        },
        "auth": {
            "token_path": str(paths.token_path),
            "scopes": credentials.scopes or [],
        },
        "comments": comments,
        "comment_count": len(comments),
        "next_page_token": next_page_token,
    }


def auth_status(paths: AuthPaths) -> Dict[str, Any]:
    payload: Dict[str, Any] = {
        "client_secret_path": str(paths.client_secret_path),
        "token_path": str(paths.token_path),
        "drive_readonly_scope_required": DRIVE_READONLY_SCOPE,
        "client_secret_exists": paths.client_secret_path.exists(),
        "token_exists": paths.token_path.exists(),
    }
    if not paths.token_path.exists():
        return payload
    credentials = Credentials.from_authorized_user_file(str(paths.token_path))
    payload["granted_scopes"] = credentials.scopes or []
    payload["has_required_scope"] = DRIVE_READONLY_SCOPE in (credentials.scopes or [])
    payload["expired"] = credentials.expired
    payload["has_refresh_token"] = bool(credentials.refresh_token)
    return payload


def build_server(context: ServerContext) -> Server:
    app = Server(SERVER_NAME)

    @app.list_tools()
    async def list_tools() -> List[types.Tool]:
        return [
            types.Tool(
                name="get_google_doc_comments",
                description=(
                    "Read comment threads from a Google Doc via the Google Drive comments API. "
                    "Pass either the full document URL or the file ID."
                ),
                inputSchema={
                    "type": "object",
                    "properties": {
                        "document_url_or_id": {
                            "type": "string",
                            "description": "Google Doc URL or the Drive file ID.",
                        },
                        "include_resolved": {
                            "type": "boolean",
                            "description": "Include resolved comment threads.",
                            "default": True,
                        },
                        "include_deleted": {
                            "type": "boolean",
                            "description": "Include deleted comments and replies.",
                            "default": False,
                        },
                        "page_size": {
                            "type": "integer",
                            "description": "Maximum number of comments to request per page from Google Drive.",
                            "default": 100,
                            "minimum": 1,
                            "maximum": 100,
                        },
                    },
                    "required": ["document_url_or_id"],
                },
            )
        ]

    @app.call_tool()
    async def call_tool(name: str, arguments: Dict[str, Any]) -> List[types.Content]:
        if name != "get_google_doc_comments":
            return [types.TextContent(type="text", text=f"Unknown tool: {name}")]
        try:
            document_url_or_id = str(arguments["document_url_or_id"]).strip()
            include_resolved = bool(arguments.get("include_resolved", True))
            include_deleted = bool(arguments.get("include_deleted", False))
            page_size = int(arguments.get("page_size", 100))
            payload = await fetch_comments(
                document_url_or_id=document_url_or_id,
                include_resolved=include_resolved,
                include_deleted=include_deleted,
                page_size=page_size,
                paths=context.auth_paths,
            )
        except (FileNotFoundError, PermissionError) as error:
            return [types.TextContent(type="text", text=f"Error: {error}")]
        except Exception as error:
            logging.getLogger(__name__).exception("Failed to fetch Google Doc comments")
            return [types.TextContent(type="text", text=f"Error: {error}")]
        return [types.TextContent(type="text", text=json.dumps(payload, indent=2))]

    @app.list_resources()
    async def list_resources() -> List[types.Resource]:
        return [
            types.Resource(
                uri=cast(Any, AUTH_RESOURCE_URI),
                name="Google Doc Comments Auth Status",
                description="Auth file paths and granted scopes used by the Google Doc comments MCP server.",
                mimeType="application/json",
            )
        ]

    @app.read_resource()
    async def read_resource(uri: str) -> str:
        if uri != AUTH_RESOURCE_URI:
            raise ValueError(f"Unknown resource URI: {uri}")
        return json.dumps(auth_status(context.auth_paths), indent=2)

    return app


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    context = ServerContext(auth_paths=auth_paths())
    server = build_server(context)
    async with stdio_server() as (read_stream, write_stream):
        await server.run(read_stream, write_stream, server.create_initialization_options())


def cli_main() -> None:
    asyncio.run(main())


if __name__ == "__main__":
    cli_main()
