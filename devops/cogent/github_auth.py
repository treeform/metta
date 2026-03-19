#!/usr/bin/env python3
"""Compatibility shim for GitHub auth helpers.

Primary implementations now live in credentials.py so first-rollout deployments
can safely update scripts even when this file has not been copied yet.
"""

from credentials import ensure_github_token, refresh_github_token_for_git

__all__ = ["ensure_github_token", "refresh_github_token_for_git"]
