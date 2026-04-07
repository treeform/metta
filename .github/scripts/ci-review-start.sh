#!/bin/bash
# SessionStart hook for CI agent review.
#
# Records the session start time and spawns a background timer that
# creates a warning marker after 20 minutes. The Stop hook reads
# this marker to escalate urgency.

date +%s > /tmp/ci-review-start-time

# Background timer: create warning marker after 20 minutes
(sleep 1200 && touch /tmp/ci-review-time-warning) &

exit 0
