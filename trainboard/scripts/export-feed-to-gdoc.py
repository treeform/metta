#!/usr/bin/env -S uv run --no-project
# /// script
# requires-python = ">=3.12"
# dependencies = [
#     "boto3",
#     "google-api-python-client",
#     "google-auth",
# ]
# ///
"""Export trainboard feed items from S3 to a Google Doc.

Reads feed JSON objects from S3, renders a plain-text report, and overwrites
a Google Doc with the result. Designed to run on the cogent EC2 instance
where the IAM role provides S3 access and secrets come from Secrets Manager.

Google credentials are loaded from env vars (set them yourself, or let the
cogent credentials.py loader populate them before invoking this script).
If the env vars are empty, this script fetches them from Secrets Manager
directly so it works standalone.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from datetime import UTC, datetime

import boto3
from google.oauth2.service_account import Credentials as ServiceAccountCredentials
from googleapiclient.discovery import build as build_google_service

DEFAULT_BUCKET = "observatory-private"
TRAINBOARD_S3_PREFIX_ENV = "TRAINBOARD_S3_PREFIX"
DEFAULT_TRAINBOARD_S3_PREFIX = "trainboard/"
FEED_DIR_NAME = "feed"
GOOGLE_DOCS_SCOPES = ["https://www.googleapis.com/auth/documents"]

SECRETS_REGION = "us-east-1"
SECRET_IDS = {
    "GOOGLE_TRAINBOARD_DOCS_SERVICE_ACCOUNT_JSON": "google/trainboard-docs-service-account-json",
    "GOOGLE_TRAINBOARD_DOC_ID": "google/trainboard-doc-id",
}


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Export trainboard feed to a Google Doc")
    parser.add_argument("--bucket", default=DEFAULT_BUCKET, help=f"S3 bucket (default: {DEFAULT_BUCKET})")
    parser.add_argument(
        "--prefix",
        default=None,
        help=f"Trainboard prefix override (default from {TRAINBOARD_S3_PREFIX_ENV} or {DEFAULT_TRAINBOARD_S3_PREFIX})",
    )
    parser.add_argument("--doc-id", default=None, help="Google Doc ID override (default from secret)")
    parser.add_argument("--max-posts", type=int, default=200, help="Max feed items to include (default: 200)")
    parser.add_argument(
        "--kind",
        default=None,
        help="Only include posts whose kind starts with this value (e.g. 'analysis' matches 'analysis_report')",
    )
    parser.add_argument(
        "--since",
        default=None,
        help="Only include posts on or after this date (YYYY-MM-DD format, e.g. 2026-03-22)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Print rendered report without writing to Google Docs")
    return parser.parse_args()


def _normalize_prefix(raw_prefix: str) -> str:
    normalized = raw_prefix.strip().strip("/")
    if not normalized:
        return ""
    return f"{normalized}/"


def _feed_s3_prefix(args: argparse.Namespace) -> str:
    if args.prefix is not None:
        base = _normalize_prefix(args.prefix)
    else:
        base = _normalize_prefix(os.environ.get(TRAINBOARD_S3_PREFIX_ENV, DEFAULT_TRAINBOARD_S3_PREFIX))
    return f"{base}{FEED_DIR_NAME}/"


def _load_feed_posts(*, bucket: str, prefix: str) -> list[dict]:
    s3 = boto3.client("s3")
    paginator = s3.get_paginator("list_objects_v2")
    keys: list[str] = []
    for page in paginator.paginate(Bucket=bucket, Prefix=prefix):
        for entry in page.get("Contents", []):
            key = entry["Key"]
            if key.endswith(".json"):
                keys.append(key)

    posts: list[dict] = []
    for key in sorted(keys, reverse=True):
        body = s3.get_object(Bucket=bucket, Key=key)["Body"].read()
        posts.append(json.loads(body))
    return posts


def _parse_timestamp(ts: str) -> datetime | None:
    if ts.endswith("Z"):
        ts = f"{ts[:-1]}+00:00"
    for fmt in ("%Y-%m-%dT%H:%M:%S.%f%z", "%Y-%m-%dT%H:%M:%S%z"):
        try:
            return datetime.strptime(ts, fmt)
        except ValueError:
            continue
    return None


def _format_timestamp(ts: str) -> str:
    dt = _parse_timestamp(ts)
    if dt is not None:
        return dt.strftime("%Y-%m-%d %H:%M UTC")
    return ts


def _filter_posts(posts: list[dict], *, kind: str | None, since: datetime | None) -> list[dict]:
    filtered = posts
    if kind is not None:
        kind_lower = kind.lower()
        filtered = [p for p in filtered if p.get("kind", "").lower().startswith(kind_lower)]
    if since is not None:
        kept = []
        for p in filtered:
            dt = _parse_timestamp(p.get("timestamp", ""))
            if dt is not None and dt >= since:
                kept.append(p)
        filtered = kept
    return filtered


def _filter_and_limit_posts(
    posts: list[dict], *, kind: str | None, since: datetime | None, max_posts: int
) -> list[dict]:
    filtered = _filter_posts(posts, kind=kind, since=since)
    return filtered[:max_posts]


def render_report(
    *, posts: list[dict], bucket: str, prefix: str, kind: str | None = None, since: str | None = None
) -> str:
    generated_at = datetime.now(tz=UTC).strftime("%Y-%m-%d %H:%M UTC")
    lines = [
        "Trainboard Feed",
        "",
        f"Generated: {generated_at}",
        f"Source: s3://{bucket}/{prefix}",
        f"Items: {len(posts)}",
    ]
    if kind:
        lines.append(f"Filter (kind): {kind}")
    if since:
        lines.append(f"Filter (since): {since}")
    lines += ["", "=" * 60]

    for post in posts:
        ts = _format_timestamp(post.get("timestamp", ""))
        kind = post.get("kind", "unknown")
        header = post.get("header", "")
        body = post.get("body", "")
        link = post.get("link_url", "")

        lines.append("")
        lines.append(f"[{kind}] {header}")
        lines.append(f"  {ts}")
        if body:
            lines.append("")
            for body_line in body.splitlines():
                lines.append(f"  {body_line}")
        if link:
            lines.append(f"  Link: {link}")
        lines.append("")
        lines.append("-" * 60)

    return "\n".join(lines)


def _fetch_secret(secret_id: str) -> str:
    result = subprocess.run(
        [
            "aws",
            "secretsmanager",
            "get-secret-value",
            "--secret-id",
            secret_id,
            "--query",
            "SecretString",
            "--output",
            "text",
            "--region",
            SECRETS_REGION,
        ],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        print(f"warning: failed to fetch secret {secret_id}: {result.stderr.strip()}", file=sys.stderr)
        return ""
    return result.stdout.strip()


def _ensure_secrets() -> None:
    for env_key, secret_id in SECRET_IDS.items():
        if os.environ.get(env_key):
            continue
        value = _fetch_secret(secret_id)
        if value:
            os.environ[env_key] = value


def _resolve_doc_id(args: argparse.Namespace) -> str:
    if args.doc_id:
        return args.doc_id
    doc_id = os.environ.get("GOOGLE_TRAINBOARD_DOC_ID", "")
    if not doc_id:
        raise RuntimeError("No Google Doc ID: pass --doc-id or set GOOGLE_TRAINBOARD_DOC_ID")
    return doc_id


def _build_docs_service(sa_json: str):
    creds_info = json.loads(sa_json)
    creds = ServiceAccountCredentials.from_service_account_info(creds_info, scopes=GOOGLE_DOCS_SCOPES)
    return build_google_service("docs", "v1", credentials=creds)


def _overwrite_doc(service, doc_id: str, text: str) -> None:
    doc = service.documents().get(documentId=doc_id).execute()
    body_content = doc.get("body", {}).get("content", [])
    end_index = max((elem.get("endIndex", 1) for elem in body_content), default=1)

    requests = []
    if end_index > 2:
        requests.append({"deleteContentRange": {"range": {"startIndex": 1, "endIndex": end_index - 1}}})
    requests.append({"insertText": {"location": {"index": 1}, "text": text}})

    service.documents().batchUpdate(documentId=doc_id, body={"requests": requests}).execute()


def main() -> None:
    args = _parse_args()

    if not args.dry_run:
        _ensure_secrets()

    since_dt: datetime | None = None
    if args.since:
        since_dt = datetime.strptime(args.since, "%Y-%m-%d").replace(tzinfo=UTC)

    prefix = _feed_s3_prefix(args)
    print(f"loading feed from s3://{args.bucket}/{prefix} (max {args.max_posts})")
    posts = _load_feed_posts(bucket=args.bucket, prefix=prefix)
    print(f"loaded {len(posts)} feed items")

    posts = _filter_and_limit_posts(posts, kind=args.kind, since=since_dt, max_posts=args.max_posts)
    if args.kind or args.since:
        print(f"after filtering: {len(posts)} items")

    report = render_report(posts=posts, bucket=args.bucket, prefix=prefix, kind=args.kind, since=args.since)

    if args.dry_run:
        print()
        print(report)
        return

    doc_id = _resolve_doc_id(args)
    sa_json = os.environ.get("GOOGLE_TRAINBOARD_DOCS_SERVICE_ACCOUNT_JSON", "")
    if not sa_json:
        raise RuntimeError("GOOGLE_TRAINBOARD_DOCS_SERVICE_ACCOUNT_JSON is empty after secret loading")

    service = _build_docs_service(sa_json)
    _overwrite_doc(service, doc_id, report)
    print(f"wrote report to https://docs.google.com/document/d/{doc_id}/edit")


if __name__ == "__main__":
    main()
