#!/usr/bin/env python3
# /// script
# dependencies = ["boto3"]
# ///
"""
Download Bedrock CloudTrail events from March 1st to now, batched by day, to CSV.

Vibecoded; Slava used this to analyze logs before we enabled S3 logging.
"""

import csv
import json
import sys
from datetime import datetime, timedelta, timezone

import boto3


def main():
    start = datetime(2026, 3, 1, tzinfo=timezone.utc)  # Edit this if you need earlier events.
    end = datetime.now(timezone.utc)
    region = "us-east-1"
    output = sys.argv[1] if len(sys.argv) > 1 else "bedrock-events.csv"

    client = boto3.client("cloudtrail", region_name=region)

    fields = ["EventTime", "Username", "EventName", "ModelId", "UserAgent", "SourceIP"]

    with open(output, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(fields)

        day = start
        total = 0
        while day < end:
            next_day = min(day + timedelta(days=1), end)
            day_count = 0

            paginator = client.get_paginator("lookup_events")
            pages = paginator.paginate(
                LookupAttributes=[{"AttributeKey": "EventSource", "AttributeValue": "bedrock.amazonaws.com"}],
                StartTime=day,
                EndTime=next_day,
            )

            for page in pages:
                for event in page["Events"]:
                    detail = json.loads(event.get("CloudTrailEvent", "{}"))
                    params = detail.get("requestParameters") or {}
                    event_time = event.get("EventTime", "")
                    if hasattr(event_time, "isoformat"):
                        event_time = event_time.isoformat()
                    writer.writerow(
                        [
                            event_time,
                            event.get("Username", ""),
                            event.get("EventName", ""),
                            params.get("modelId", ""),
                            detail.get("userAgent", ""),
                            detail.get("sourceIPAddress", ""),
                        ]
                    )
                    day_count += 1

            total += day_count
            print(f"{day.strftime('%Y-%m-%d')}: {day_count:>6} events  (total: {total})")
            sys.stdout.flush()
            day = next_day

    print(f"\nDone. {total} events written to {output}")


if __name__ == "__main__":
    main()
