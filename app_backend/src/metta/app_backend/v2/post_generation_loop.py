"""Periodic post generation loop.

Runs alongside the round runner, generating daily leaderboard posts
for all active divisions once per day (Pacific time).
"""

from __future__ import annotations

import asyncio
import logging

from metta.app_backend.database import db_session
from metta.app_backend.v2.post_generator import generate_posts

logger = logging.getLogger(__name__)

POST_GENERATION_POLL_SECONDS = 300.0


async def run_post_generation_forever(poll_seconds: float = POST_GENERATION_POLL_SECONDS) -> None:
    while True:
        async with db_session() as session:
            posts = await generate_posts(session)
            if posts:
                logger.info("Post generation: created %d posts", len(posts))
        await asyncio.sleep(poll_seconds)
