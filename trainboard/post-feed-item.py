#!/usr/bin/env python3
"""Post a trainboard feed item to S3."""

import argparse
import json
import os
import uuid
from datetime import UTC, datetime

import boto3

DEFAULT_BUCKET = "observatory-private"
TRAINBOARD_S3_PREFIX_ENV = "TRAINBOARD_S3_PREFIX"
DEFAULT_TRAINBOARD_S3_PREFIX = "trainboard/"
FEED_DIR_NAME = "feed"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Post a trainboard feed item to S3")
    parser.add_argument("--kind", required=True, help="Feed item kind (free-form string)")
    parser.add_argument("--header", required=True, help="Feed item header text")
    parser.add_argument("--body", required=True, help="Feed item body text")
    parser.add_argument("--link-url", default="", help="Optional link URL")
    parser.add_argument("--bucket", default=DEFAULT_BUCKET, help=f"S3 bucket name (default: {DEFAULT_BUCKET})")
    parser.add_argument(
        "--prefix",
        default=None,
        help=f"Trainboard prefix override (default from {TRAINBOARD_S3_PREFIX_ENV} or {DEFAULT_TRAINBOARD_S3_PREFIX})",
    )
    return parser.parse_args()


def _normalize_prefix(raw_prefix: str) -> str:
    normalized = raw_prefix.strip().strip("/")
    if not normalized:
        return ""
    return f"{normalized}/"


def _feed_prefix(args: argparse.Namespace) -> str:
    if args.prefix is not None:
        base_prefix = _normalize_prefix(args.prefix)
    else:
        env_prefix = os.environ.get(TRAINBOARD_S3_PREFIX_ENV, DEFAULT_TRAINBOARD_S3_PREFIX)
        base_prefix = _normalize_prefix(env_prefix)
    return f"{base_prefix}{FEED_DIR_NAME}/"


def _iso_timestamp(now: datetime) -> str:
    return now.isoformat().replace("+00:00", "Z")


def _key_timestamp(now: datetime) -> str:
    return now.strftime("%Y-%m-%dT%H%M%SZ")


def build_payload(args: argparse.Namespace, *, now: datetime) -> dict[str, str]:
    payload: dict[str, str] = {
        "kind": args.kind,
        "timestamp": _iso_timestamp(now),
        "header": args.header,
        "body": args.body,
    }
    if args.link_url:
        payload["link_url"] = args.link_url
    return payload


def main() -> None:
    args = parse_args()
    now = datetime.now(tz=UTC)
    key = f"{_feed_prefix(args)}{_key_timestamp(now)}-{uuid.uuid4().hex[:8]}.json"
    payload = build_payload(args, now=now)

    boto3.client("s3").put_object(
        Bucket=args.bucket,
        Key=key,
        Body=json.dumps(payload).encode("utf-8"),
        ContentType="application/json",
    )
    print(key)


if __name__ == "__main__":
    main()
