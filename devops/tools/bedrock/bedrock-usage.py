#!/usr/bin/env python3
# /// script
# dependencies = ["rich"]
# ///
"""
Count Bedrock API calls per user from CloudTrail CSV export.

See also: download-bedrock-events.py
"""

import csv
import re
import sys
from collections import Counter

from rich.console import Console
from rich.table import Table

MODEL_MAP = {
    "opus-4-6": re.compile(r"claude-opus-4-6"),
    "opus-4-5": re.compile(r"claude-opus-4-5"),
    "opus-4-1": re.compile(r"claude-opus-4-1|claude-opus-4-20250514"),
    "sonnet-4-6": re.compile(r"claude-sonnet-4-6"),
    "sonnet-4-5": re.compile(r"claude-sonnet-4-5-20250929"),
    "sonnet-4": re.compile(r"claude-sonnet-4-20250514"),
    "sonnet-3.7": re.compile(r"claude-3-7-sonnet"),
    "sonnet-3.5v2": re.compile(r"claude-3-5-sonnet-20241022"),
    "sonnet-3.5": re.compile(r"claude-3-5-sonnet-20240620"),
    "haiku-4.5": re.compile(r"claude-haiku-4-5|claude-3-5-haiku"),
    "haiku-3": re.compile(r"claude-3-haiku"),
}


def classify_model(raw: str) -> str:
    for name, pattern in MODEL_MAP.items():
        if pattern.search(raw):
            return name
    return "other"


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "bedrock-events.csv"
    with open(path) as f:
        reader = csv.DictReader(f)
        events = list(reader)

    calls_per_user: Counter[str] = Counter()
    models_per_user: dict[str, Counter[str]] = {}

    for event in events:
        username = (event["Username"] or "<unknown>").removesuffix("@softmax.com")
        model = classify_model(event["ModelId"] or "")
        calls_per_user[username] += 1
        models_per_user.setdefault(username, Counter())[model] += 1

    all_models = sorted(
        {m for mc in models_per_user.values() for m in mc if m != "other"},
        key=lambda m: -sum(mc[m] for mc in models_per_user.values()),
    )
    columns = all_models + ["other"]

    table = Table(title=f"Bedrock API calls ({len(events):,} total)", show_lines=False)
    table.add_column("User", style="bold")
    table.add_column("Total", justify="right", style="bold")
    table.add_column("%", justify="right", style="dim")
    for col in columns:
        table.add_column(col, justify="right")

    for user, total in calls_per_user.most_common():
        mc = models_per_user[user]
        pct = f"{total / len(events) * 100:.1f}"
        row = [str(mc[col]) if mc[col] else "" for col in columns]
        table.add_row(user, f"{total:,}", pct, *row)

    Console().print(table)


if __name__ == "__main__":
    main()
