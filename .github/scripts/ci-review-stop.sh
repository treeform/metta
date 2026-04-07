#!/bin/bash
# Stop hook for CI agent review.
#
# The agent must send REVIEW_COMPLETE to signal it is done. If it tries
# to stop without that signal, it gets blocked with instructions to
# either continue reviewing or terminate with REVIEW_COMPLETE.
#
# After 20 minutes (marker set by ci-review-start.sh), the message
# escalates to tell the agent to wrap up quickly.

INPUT=$(cat)

STOP_HOOK_ACTIVE=$(echo "$INPUT" | jq -r '.stop_hook_active')
if [ "$STOP_HOOK_ACTIVE" = "true" ]; then
  exit 0
fi

LAST_MESSAGE=$(echo "$INPUT" | jq -r '.last_assistant_message')

if echo "$LAST_MESSAGE" | grep -q "REVIEW_COMPLETE"; then
  exit 0
fi

if [ -f /tmp/ci-review-time-warning ]; then
  cat << EOF
{
  "decision": "block",
  "reason": "You are running low on time. Finish posting any remaining review comments now. When you are done, send the message REVIEW_COMPLETE to end your session."
}
EOF
else
  cat << EOF
{
  "decision": "block",
  "reason": "Your review is not complete. Continue reviewing the PR and posting comments. When you have finished your review, send the message REVIEW_COMPLETE to end your session."
}
EOF
fi
