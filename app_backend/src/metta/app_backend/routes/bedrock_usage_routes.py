from __future__ import annotations

import asyncio
import logging
import time
from datetime import datetime, timedelta, timezone
from typing import Literal

import boto3
from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from metta.app_backend.auth import AuthContext, require_auth

logger = logging.getLogger(__name__)
TEAM_AUTH = Depends(require_auth(require_softmax_team_member=True))

ATHENA_WORKGROUP = "bedrock-logs"
ATHENA_DATABASE = "bedrock_logs"
ATHENA_TABLE = "model_invocations"
LOG_START_DATE = "2026/04/06"
CACHE_TTL_SECONDS = 300  # 5 minutes

_cache: dict[str, tuple[float, list[BedrockUsageRow]]] = {}
_cache_locks: dict[str, asyncio.Lock] = {}


class BedrockUsageRow(BaseModel):
    user_arn: str
    model_id: str
    invocations: int
    input_tokens: int
    cache_read_tokens: int
    cache_write_tokens: int
    output_tokens: int


class BedrockUsageResponse(BaseModel):
    period: str
    rows: list[BedrockUsageRow]


def _date_filter(period: str) -> str:
    today = datetime.now(timezone.utc)
    if period == "day":
        return today.strftime("%Y/%m/%d")
    if period == "week":
        return (today - timedelta(days=7)).strftime("%Y/%m/%d")
    if period == "month":
        return (today - timedelta(days=30)).strftime("%Y/%m/%d")
    return LOG_START_DATE


def _build_query(period: str) -> str:
    date_from = _date_filter(period)
    return f"""\
SELECT user_arn, model_id, invocations, input_tokens,
       cache_read_tokens, cache_write_tokens, output_tokens
FROM (
  SELECT
    identity.arn AS user_arn,
    modelid AS model_id,
    COUNT(*) AS invocations,
    SUM(input.inputTokenCount) AS input_tokens,
    COALESCE(SUM(input.cacheReadInputTokenCount), 0) AS cache_read_tokens,
    COALESCE(SUM(input.cacheWriteInputTokenCount), 0) AS cache_write_tokens,
    SUM(output.outputTokenCount) AS output_tokens,
    SUM(COUNT(*)) OVER (PARTITION BY identity.arn) AS user_total_invocations
  FROM {ATHENA_DATABASE}.{ATHENA_TABLE}
  WHERE date >= '{date_from}'
  GROUP BY identity.arn, modelid
)
ORDER BY user_total_invocations DESC, user_arn, invocations DESC
"""


def _run_athena_query(period: str) -> list[BedrockUsageRow]:
    athena = boto3.client("athena")
    query = _build_query(period)

    execution = athena.start_query_execution(
        QueryString=query,
        WorkGroup=ATHENA_WORKGROUP,
    )
    execution_id = execution["QueryExecutionId"]

    while True:
        result = athena.get_query_execution(QueryExecutionId=execution_id)
        state = result["QueryExecution"]["Status"]["State"]
        if state in ("SUCCEEDED", "FAILED", "CANCELLED"):
            break
        time.sleep(0.5)

    if state != "SUCCEEDED":
        reason = result["QueryExecution"]["Status"].get("StateChangeReason", "Unknown error")
        raise RuntimeError(f"Athena query {state}: {reason}")

    rows: list[BedrockUsageRow] = []
    next_token: str | None = None
    is_first_page = True
    while True:
        kwargs: dict = {"QueryExecutionId": execution_id}
        if next_token:
            kwargs["NextToken"] = next_token
        results = athena.get_query_results(**kwargs)
        page_rows = results["ResultSet"]["Rows"]
        if is_first_page:
            page_rows = page_rows[1:]  # skip header
            is_first_page = False
        for row in page_rows:
            data = row["Data"]
            rows.append(
                BedrockUsageRow(
                    user_arn=data[0].get("VarCharValue", ""),
                    model_id=data[1].get("VarCharValue", ""),
                    invocations=int(data[2].get("VarCharValue", "0")),
                    input_tokens=int(data[3].get("VarCharValue", "0")),
                    cache_read_tokens=int(data[4].get("VarCharValue", "0")),
                    cache_write_tokens=int(data[5].get("VarCharValue", "0")),
                    output_tokens=int(data[6].get("VarCharValue", "0")),
                )
            )
        next_token = results.get("NextToken")
        if not next_token:
            break
    return rows


def create_bedrock_usage_router() -> APIRouter:
    router = APIRouter(prefix="/admin", tags=["admin"])

    @router.get("/bedrock-usage", response_model=BedrockUsageResponse)
    async def get_bedrock_usage(
        period: Literal["day", "week", "month", "all"] = Query(default="week"),
        _user: AuthContext = TEAM_AUTH,
    ) -> BedrockUsageResponse:
        lock = _cache_locks.setdefault(period, asyncio.Lock())
        async with lock:
            cached = _cache.get(period)
            if cached and time.monotonic() - cached[0] < CACHE_TTL_SECONDS:
                return BedrockUsageResponse(period=period, rows=cached[1])
            rows = await asyncio.to_thread(_run_athena_query, period)
            _cache[period] = (time.monotonic(), rows)
            return BedrockUsageResponse(period=period, rows=rows)

    return router
