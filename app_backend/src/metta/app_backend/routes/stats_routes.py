import asyncio
import json
import logging
import re
import tempfile
import uuid
from datetime import datetime
from typing import Annotated, Any, Literal, Optional

import aioboto3
import duckdb
from botocore.config import Config
from botocore.exceptions import ClientError
from fastapi import APIRouter, Body, Depends, HTTPException, Query, status
from pydantic import AfterValidator, BaseModel, Field, field_validator
from sqlmodel import col, select

from metta.app_backend.auth import (
    AuthContext,
    can_access_team_routes,
    maybe_auth,
    no_auth,
    require_auth,
)
from metta.app_backend.database import db_session
from metta.app_backend.models.container_images import ContainerImage, ContainerImageId, ContainerImageStatus
from metta.app_backend.models.players import PlayerId
from metta.app_backend.models.policies import Policy, PolicyVersion
from metta.app_backend.notifications.discord import announce_first_policy_submission
from metta.app_backend.policy_artifacts import policy_s3_bucket as configured_policy_s3_bucket
from metta.app_backend.policy_artifacts import policy_s3_key_from_path
from metta.app_backend.queries import episode_queries, policy_queries
from metta.app_backend.queries.episode_metrics import (
    aggregate_policy_agent_counts,
    aggregate_policy_metrics,
    filter_agent_metrics,
)
from metta.app_backend.queries.episode_queries import EpisodeWithTags
from metta.app_backend.queries.player_queries import get_or_create_default_player
from metta.app_backend.queries.policy_queries import PolicyNameTakenError
from metta.app_backend.route_logger import timed_http_handler
from metta.app_backend.routes.docs_routes import exclude_from_public_docs, public_api
from metta.app_backend.user_data import Ownable, fill_user_data
from mettagrid.runner.episode_runner import MAX_POLICY_SIZE_BYTES

logger = logging.getLogger(__name__)
TEAM_AUTH = Depends(require_auth(require_softmax_team_member=True))
USER_AUTH = Depends(require_auth())
SUBMITTER_AUTH = Depends(require_auth(allow_player=True))
OPTIONAL_AUTH = Depends(maybe_auth())
OWNER_OPTIONAL_AUTH = Depends(maybe_auth(allow_player=True))
PUBLIC_AUTH = Depends(no_auth())


POLICY_NAME_MAX_LENGTH = 64
_POLICY_SEARCH_VERSION_RE = re.compile(r"^(.*?)(?::v|:)(\d+)$", re.IGNORECASE)


def _validate_policy_name(name: str) -> str:
    if ":" in name:
        raise ValueError("Policy name must not contain ':'")
    if len(name) > POLICY_NAME_MAX_LENGTH:
        raise ValueError(f"Policy name must be at most {POLICY_NAME_MAX_LENGTH} characters")
    return name


PolicyName = Annotated[str, AfterValidator(_validate_policy_name)]


def _parse_policy_search_query(query: str) -> tuple[str, int | None]:
    trimmed = query.strip()
    if not trimmed:
        return "", None

    match = _POLICY_SEARCH_VERSION_RE.fullmatch(trimmed)
    if match is None:
        return trimmed, None

    name = match.group(1).strip()
    if not name:
        return trimmed, None
    return name, int(match.group(2))


def _submission_s3_key(user: AuthContext, upload_id: uuid.UUID) -> str:
    return f"cogames/submissions/{user.id}/{upload_id}.zip"


class PolicyRow(Ownable):
    id: uuid.UUID
    name: str
    created_at: datetime
    attributes: dict[str, Any]
    version_count: int
    latest_version_id: uuid.UUID | None = None
    latest_version: int | None = None
    latest_version_created_at: datetime | None = None

    @classmethod
    def from_model(
        cls,
        policy: Policy,
        version_count: int | None = None,
        latest_version_id: uuid.UUID | None = None,
        latest_version: int | None = None,
        latest_version_created_at: datetime | None = None,
    ) -> "PolicyRow":
        return cls(
            id=policy.id,
            name=policy.name,
            created_at=policy.created_at,
            user_id=policy.user_id,
            attributes=policy.attributes or {},
            version_count=(
                version_count if version_count is not None else (len(policy.versions) if policy.versions else 0)
            ),
            latest_version_id=latest_version_id,
            latest_version=latest_version,
            latest_version_created_at=latest_version_created_at,
        )


class PolicyVersionRow(Ownable):
    id: uuid.UUID
    policy_id: uuid.UUID
    name: str
    version: int
    created_at: datetime
    policy_created_at: datetime
    tags: dict[str, str] = Field(default_factory=dict)
    attributes: dict[str, Any] = Field(default_factory=dict)
    internal_id: int | None = None
    s3_path: str | None = None
    container_image_id: ContainerImageId | None = None

    @classmethod
    def from_model(cls, pv: PolicyVersion, include_internal: bool = False) -> "PolicyVersionRow":
        return cls(
            id=pv.id,
            policy_id=pv.policy_id,
            name=pv.policy.name,
            version=pv.version,
            created_at=pv.created_at,
            policy_created_at=pv.policy.created_at,
            user_id=pv.policy.user_id,
            tags={tag.key: tag.value for tag in pv.tags} if pv.tags else {},
            attributes=pv.attributes or {},
            internal_id=pv.internal_id if include_internal else None,
            s3_path=pv.s3_path if include_internal else None,
            container_image_id=pv.container_image_id if include_internal else None,
        )


# Request/Response Models
class UUIDResponse(BaseModel):
    id: uuid.UUID


class PolicyVersionResponse(BaseModel):
    id: uuid.UUID
    name: str
    version: int
    pools: list[str] | None = None
    submit_error: str | None = None


class PolicyCreate(BaseModel):
    name: PolicyName
    attributes: dict[str, Any] = Field(default_factory=dict)
    is_system_policy: bool = False


class PolicyVersionCreate(BaseModel):
    policy_spec: dict[str, Any] = Field(default_factory=dict)
    git_hash: str | None = None
    attributes: dict[str, Any] = Field(default_factory=dict)
    s3_path: str | None = None
    container_image_id: ContainerImageId | None = None


class EpisodeCreate(BaseModel):
    agent_policy_versions: dict[int, uuid.UUID]
    # agent_id -> metric_name -> metric_value
    agent_metrics: dict[int, dict[str, float]]
    primary_policy_id: uuid.UUID | None = None
    replay_url: str | None = None
    attributes: dict[str, Any] = Field(default_factory=dict)
    eval_task_id: uuid.UUID | None = None
    tags: list[tuple[str, str]] = Field(default_factory=list)
    thumbnail_url: str | None = None


class EpisodeResponse(BaseModel):
    id: uuid.UUID


class BulkEpisodeUploadResponse(BaseModel):
    """Response for bulk episode upload."""

    episodes_created: int
    duckdb_s3_uri: str


class PresignedUploadUrlResponse(BaseModel):
    """Response containing presigned URL for direct S3 upload."""

    upload_url: str
    s3_key: str
    upload_id: uuid.UUID


class CompleteBulkUploadRequest(BaseModel):
    """Request to complete a bulk upload."""

    upload_id: uuid.UUID


_SECRET_KEY_RE = re.compile(r"^[A-Z_][A-Z0-9_]*$")
_SECRET_KEY_DENYLIST = frozenset(
    {
        "PATH",
        "LD_PRELOAD",
        "LD_LIBRARY_PATH",
        "LD_AUDIT",
        "LD_DEBUG",
        "LD_PROFILE",
        "PYTHONPATH",
        "PYTHONSTARTUP",
        "PYTHONHOME",
        "HOME",
        "SHELL",
        "IFS",
        "ENV",
        "BASH_ENV",
    }
)
_SECRET_MAX_KEYS = 50
_SECRET_KEY_MAX_LEN = 128
_SECRET_VALUE_MAX_LEN = 4096
# https://docs.aws.amazon.com/secretsmanager/latest/userguide/reference_limits.html#quotas
# AWS only allows 65,536 characters in total as a secrets value.
_SECRETS_JSON_MAX_LEN = 65536


def _policy_secret_name(policy_version_id: uuid.UUID) -> str:
    return f"cogames/policy-secrets/{policy_version_id}"


def _validate_policy_secret_env(v: dict[str, str]) -> dict[str, str]:
    if len(v) > _SECRET_MAX_KEYS:
        raise ValueError(f"policy_secret_env may contain at most {_SECRET_MAX_KEYS} keys")
    for key, value in v.items():
        if len(key) > _SECRET_KEY_MAX_LEN:
            raise ValueError(f"Secret key too long (max {_SECRET_KEY_MAX_LEN} chars): {key!r}")
        if not _SECRET_KEY_RE.match(key):
            raise ValueError(
                f"Secret key {key!r} is invalid: must match [A-Z_][A-Z0-9_]* "
                "(uppercase letters, digits, underscores only)"
            )
        if key in _SECRET_KEY_DENYLIST:
            raise ValueError(f"Secret key {key!r} is reserved and cannot be overridden")
        if len(value) > _SECRET_VALUE_MAX_LEN:
            raise ValueError(f"Secret value for {key!r} too long (max {_SECRET_VALUE_MAX_LEN} chars)")
    return v


async def _create_policy_secret_env(policy_version_id: uuid.UUID, policy_secret_env: dict[str, str]) -> None:
    import boto3 as _boto3  # noqa: PLC0415

    secret_value = json.dumps(policy_secret_env)
    secret_value_len = len(secret_value)
    if secret_value_len > _SECRETS_JSON_MAX_LEN:
        raise HTTPException(
            413,
            f"Too many characters in 'policy_secret_env' ({secret_value_len}). "
            f"Serialized length must not exceed {_SECRETS_JSON_MAX_LEN} characters.",
        )

    await asyncio.to_thread(
        _boto3.client("secretsmanager").create_secret,
        Name=_policy_secret_name(policy_version_id),
        SecretString=secret_value,
    )
    logger.info("Created policy secrets for %s", policy_version_id)


async def _delete_policy_secret_env(policy_version_id: uuid.UUID) -> None:
    import boto3 as _boto3  # noqa: PLC0415

    await asyncio.to_thread(
        _boto3.client("secretsmanager").delete_secret,
        SecretId=_policy_secret_name(policy_version_id),
        ForceDeleteWithoutRecovery=True,
    )
    logger.info("Deleted policy secrets for %s after failure", policy_version_id)


class CompletePolicySubmitRequest(BaseModel):
    """Request to complete a policy submission after uploading to S3."""

    upload_id: uuid.UUID
    name: PolicyName
    season: str | None = None
    policy_secret_env: dict[str, str] = Field(default_factory=dict)

    @field_validator("policy_secret_env")
    @classmethod
    def validate_secret_env(cls, v: dict[str, str]) -> dict[str, str]:
        return _validate_policy_secret_env(v)

    def __repr__(self) -> str:
        redacted = {k: "***" for k in self.policy_secret_env}
        return (
            f"CompletePolicySubmitRequest(upload_id={self.upload_id!r}, "
            f"name={self.name!r}, season={self.season!r}, "
            f"policy_secret_env={redacted!r})"
        )


class CompleteDockerImagePolicyRequest(BaseModel):
    name: PolicyName
    container_image_id: ContainerImageId
    run: list[str] | None = Field(default=None, min_length=1)
    env: dict[str, str] | None = None
    policy_secret_env: dict[str, str] = Field(default_factory=dict)

    @field_validator("policy_secret_env")
    @classmethod
    def validate_secret_env(cls, v: dict[str, str]) -> dict[str, str]:
        return _validate_policy_secret_env(v)


class EpisodeQueryRequest(BaseModel):
    primary_policy_version_ids: Optional[list[uuid.UUID]] = None
    episode_ids: Optional[list[uuid.UUID]] = None
    tag_filters: Optional[dict[str, Optional[list[str]]]] = None
    limit: Optional[int] = 200
    offset: int = 0


class EpisodeQueryResponse(BaseModel):
    episodes: list[EpisodeWithTags]


class PoliciesResponse(BaseModel):
    entries: list[PolicyRow]
    total_count: int


class PolicyVersionsResponse(BaseModel):
    entries: list[PolicyVersionRow]
    total_count: int


@public_api
def create_stats_router() -> APIRouter:
    policy_s3_bucket = configured_policy_s3_bucket()
    router = APIRouter(prefix="/stats", tags=["stats"])

    async def _create_policy_version_from_s3_key(
        name: str,
        user_id: str,
        s3_key: str,
        policy_version_id: uuid.UUID | None = None,
        player_id: PlayerId | None = None,
    ) -> PolicyVersionResponse:
        s3_path = f"s3://{policy_s3_bucket}/{s3_key}"
        async with db_session():
            try:
                policy_id = await policy_queries.upsert_policy(name=name, user_id=user_id, attributes={})
            except PolicyNameTakenError as e:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e)) from None
            policy_version_id = await policy_queries.create_policy_version(
                policy_id=policy_id,
                s3_path=s3_path,
                git_hash=None,
                policy_spec={},
                attributes={},
                id=policy_version_id,
                player_id=player_id,
            )
            pv = await policy_queries.get_policy_version_with_name(policy_version_id)
            if pv is None:
                raise HTTPException(status_code=500, detail="Failed to retrieve created policy version")
            return PolicyVersionResponse(id=policy_version_id, name=pv.policy.name, version=pv.version)

    async def _create_docker_image_policy_version(
        name: str,
        user_id: str,
        container_image_id: ContainerImageId,
        player_id: PlayerId | None,
        run: list[str] | None,
        env: dict[str, str] | None,
        policy_version_id: uuid.UUID | None = None,
    ) -> PolicyVersionResponse:
        async with db_session():
            try:
                policy_id = await policy_queries.upsert_policy(name=name, user_id=user_id, attributes={})
            except PolicyNameTakenError as e:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e)) from None
            policy_version_id = await policy_queries.create_policy_version(
                policy_id=policy_id,
                s3_path=None,
                git_hash=None,
                policy_spec={},
                attributes={"kind": "docker-img"} | ({"run": run} if run else {}) | ({"env": env} if env else {}),
                id=policy_version_id,
                player_id=player_id,
                container_image_id=container_image_id,
            )
            pv = await policy_queries.get_policy_version_with_name(policy_version_id)
            if pv is None:
                raise HTTPException(status_code=500, detail="Failed to retrieve created policy version")
            return PolicyVersionResponse(id=policy_version_id, name=pv.policy.name, version=pv.version)

    @router.post("/policies")
    @timed_http_handler
    async def upsert_policy(
        policy: PolicyCreate,
        user: AuthContext = TEAM_AUTH,
    ) -> UUIDResponse:
        """
        Internal endpoint. Cogames uploads use submit/presigned-url and submit/complete.
        """
        if policy.is_system_policy:
            user_id = "system"
        else:
            user_id = user.id

        try:
            policy_id = await policy_queries.upsert_policy(
                name=policy.name, user_id=user_id, attributes=policy.attributes
            )
        except PolicyNameTakenError as e:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e)) from None
        return UUIDResponse(id=policy_id)

    @router.post("/policies/{policy_id_str}/versions")
    @timed_http_handler
    async def create_policy_version(
        policy_id_str: str,
        policy_version: PolicyVersionCreate,
        user: AuthContext = TEAM_AUTH,
    ) -> UUIDResponse:
        """
        Internal endpoint. Cogames uploads use submit/presigned-url and submit/complete.
        """
        policy_id = uuid.UUID(policy_id_str)
        if policy_version.s3_path is not None:
            policy_s3_key_from_path(policy_version.s3_path)
        # We could check policy ownership here, but this route is softmax-only, and doing this for other users can
        # sometimes be convenient for debugging.
        # Related: https://app.asana.com/1/1209016784099267/task/1212896601632585/comment/1213074742971731?focus=true
        policy_version_id = await policy_queries.create_policy_version(
            policy_id=policy_id,
            s3_path=policy_version.s3_path,
            git_hash=policy_version.git_hash,
            policy_spec=policy_version.policy_spec,
            attributes=policy_version.attributes,
            container_image_id=policy_version.container_image_id,
        )
        return UUIDResponse(id=policy_version_id)

    @router.put("/policy-versions/{policy_version_id_str}/tags")
    @exclude_from_public_docs
    @timed_http_handler
    async def update_policy_version_tags_route(
        policy_version_id_str: str,
        tags: Annotated[dict[str, str], Body(...)],
        user: AuthContext = TEAM_AUTH,
    ) -> UUIDResponse:
        policy_version_id = uuid.UUID(policy_version_id_str)
        await policy_queries.upsert_policy_version_tags(policy_version_id, tags)
        return UUIDResponse(id=policy_version_id)

    @router.post("/policies/submit/presigned-url")
    @timed_http_handler
    async def get_submit_policy_presigned_url(
        user: AuthContext = SUBMITTER_AUTH,
    ) -> PresignedUploadUrlResponse:
        upload_id = uuid.uuid4()
        s3_key = _submission_s3_key(user, upload_id)

        session = aioboto3.Session()
        async with session.client("s3", config=Config(signature_version="s3v4")) as s3_client:  # type: ignore
            presigned_url = await s3_client.generate_presigned_url(
                "put_object",
                Params={
                    "Bucket": policy_s3_bucket,
                    "Key": s3_key,
                    "ContentType": "application/zip",
                },
                ExpiresIn=3600,
            )

        return PresignedUploadUrlResponse(upload_url=presigned_url, s3_key=s3_key, upload_id=upload_id)

    @router.post("/policies/submit/complete")
    @timed_http_handler
    async def complete_policy_submit(
        request: CompletePolicySubmitRequest,
        user: AuthContext = SUBMITTER_AUTH,
    ) -> PolicyVersionResponse:
        s3_key = _submission_s3_key(user, request.upload_id)
        is_first_submission = (
            request.season is not None and (await policy_queries.count_policy_submissions_for_user(user.id)) == 0
        )

        session = aioboto3.Session()
        async with session.client("s3") as s3_client:  # type: ignore
            try:
                resp = await s3_client.head_object(Bucket=policy_s3_bucket, Key=s3_key)
            except ClientError as e:
                raise HTTPException(status_code=400, detail=f"Uploaded submission not found in S3: {str(e)}") from e

            actual_size = resp["ContentLength"]
            if actual_size > MAX_POLICY_SIZE_BYTES:
                await s3_client.delete_object(Bucket=policy_s3_bucket, Key=s3_key)
                raise HTTPException(
                    413,
                    f"Policy too large: {actual_size / (1024 * 1024):.0f} MB "
                    f"(max {MAX_POLICY_SIZE_BYTES // (1024 * 1024)} MB)",
                )

        # Store secrets BEFORE creating the DB record so that a Secrets Manager failure
        # leaves no orphaned policy version and retries remain clean.
        pre_generated_id: uuid.UUID | None = None
        if request.policy_secret_env:
            pre_generated_id = uuid.uuid4()
            await _create_policy_secret_env(pre_generated_id, request.policy_secret_env)

        try:
            player_id = None if not user.is_player else PlayerId.validate(user.subject_id)
            result = await _create_policy_version_from_s3_key(
                name=request.name,
                user_id=user.id,
                s3_key=s3_key,
                policy_version_id=pre_generated_id,
                player_id=player_id,
            )
        except Exception:
            # If policy creation fails, delete any previously-created secrets so callers can safely retry.
            if pre_generated_id is not None:
                try:
                    await _delete_policy_secret_env(pre_generated_id)
                except Exception:
                    logger.warning(
                        "Failed to delete policy secrets for %s after failure", pre_generated_id, exc_info=True
                    )
            raise

        if request.season:
            from metta.app_backend.tournament.commissioners.factory import build_commissioner  # noqa: PLC0415
            from metta.app_backend.tournament.registry import SEASONS  # noqa: PLC0415
            from metta.app_backend.tournament.season_resolver import resolve_season  # noqa: PLC0415

            if request.season not in SEASONS:
                raise HTTPException(400, f"Season '{request.season}' not found")
            try:
                async with db_session() as session:
                    season = await resolve_season(session, request.season)
                if season is None:
                    raise ValueError(f"Season '{request.season}' not found")
                commissioner = await build_commissioner(request.season, season_id=season.id)
                pool_names = await commissioner.submit(result.id)
                result.pools = pool_names
                if is_first_submission:
                    await announce_first_policy_submission(
                        user_id=user.id,
                        fallback_email=user.email,
                        policy_name=result.name,
                        policy_version=result.version,
                        policy_version_id=result.id,
                        season_name=request.season,
                    )
            except Exception:
                logger.warning("Failed to submit %s to season %r", result.id, request.season, exc_info=True)
                result.submit_error = f"Failed to submit to season '{request.season}'"

        return result

    @router.post("/policies/docker-img/complete")
    @timed_http_handler
    async def complete_docker_image_policy(
        request: CompleteDockerImagePolicyRequest,
        user: AuthContext = SUBMITTER_AUTH,
    ) -> PolicyVersionResponse:
        async with db_session(read_only=True) as session:
            image = (
                await session.execute(
                    select(ContainerImage).where(
                        col(ContainerImage.container_image_id) == request.container_image_id,
                        col(ContainerImage.user_id) == user.id,
                    )
                )
            ).scalar_one_or_none()
            if image is None:
                raise HTTPException(status_code=404, detail=f"Container image {request.container_image_id} not found")
            if image.status != ContainerImageStatus.READY or image.image_digest is None:
                raise HTTPException(
                    status_code=400,
                    detail=f"Container image {request.container_image_id} is not ready",
                )

        if user.is_player:
            player_id = PlayerId.validate(user.subject_id)
        else:
            async with db_session() as session:
                player_id = (await get_or_create_default_player(session, user)).player_id
        policy_version_id = uuid.uuid4() if request.policy_secret_env else None
        if policy_version_id is not None:
            await _create_policy_secret_env(policy_version_id, request.policy_secret_env)

        try:
            result = await _create_docker_image_policy_version(
                name=request.name,
                user_id=user.id,
                container_image_id=request.container_image_id,
                player_id=player_id,
                run=request.run,
                env=request.env,
                policy_version_id=policy_version_id,
            )
        except Exception:
            if policy_version_id is not None:
                try:
                    await _delete_policy_secret_env(policy_version_id)
                except Exception:
                    logger.warning(
                        "Failed to delete policy secrets for %s after failure", policy_version_id, exc_info=True
                    )
            raise
        return result

    @router.post("/episodes/bulk_upload/presigned-url")
    @timed_http_handler
    async def get_bulk_upload_presigned_url(
        user: AuthContext = TEAM_AUTH,  # only softmax users can bulk-upload
    ) -> PresignedUploadUrlResponse:
        upload_id = uuid.uuid4()
        s3_key = f"episodes/{upload_id}.duckdb"

        session = aioboto3.Session()
        async with session.client("s3", config=Config(signature_version="s3v4")) as s3_client:  # type: ignore
            presigned_url = await s3_client.generate_presigned_url(
                "put_object",
                Params={
                    "Bucket": policy_s3_bucket,
                    "Key": s3_key,
                    "ContentType": "application/octet-stream",
                },
                ExpiresIn=3600,
            )

        return PresignedUploadUrlResponse(upload_url=presigned_url, s3_key=s3_key, upload_id=upload_id)

    @router.post("/episodes/bulk_upload/complete")
    @timed_http_handler
    async def complete_bulk_upload(
        request: CompleteBulkUploadRequest,
        user: AuthContext = TEAM_AUTH,  # only softmax users can bulk-upload
    ) -> BulkEpisodeUploadResponse:
        from metta.app_backend.episode_stats_db import (  # noqa: PLC0415
            read_agent_metrics,
            read_agent_policies,
            read_episode_tags,
            read_episodes,
        )

        upload_id = request.upload_id
        s3_key = f"episodes/{upload_id}.duckdb"
        s3_uri = f"s3://{policy_s3_bucket}/{s3_key}"

        with tempfile.NamedTemporaryFile(delete=False, suffix=".duckdb") as temp_file:
            temp_file_path = temp_file.name

        session = aioboto3.Session()
        async with session.client("s3") as s3_client:  # type: ignore
            await s3_client.download_file(policy_s3_bucket, s3_key, temp_file_path)

        conn = duckdb.connect(temp_file_path, read_only=True)

        episodes = read_episodes(conn)

        episodes_created = 0
        for episode_row in episodes:
            episode_id = uuid.UUID(episode_row[0]) if isinstance(episode_row[0], str) else episode_row[0]
            replay_url = episode_row[1]
            thumbnail_url = episode_row[2]
            attributes = episode_row[3] or {}
            eval_task_id = uuid.UUID(episode_row[4]) if isinstance(episode_row[4], str) and episode_row[4] else None

            tags = read_episode_tags(conn, str(episode_id))

            agent_policy_map_str = read_agent_policies(conn, str(episode_id))
            agent_policy_map = {agent_id: uuid.UUID(pv_id) for agent_id, pv_id in agent_policy_map_str.items()}

            raw_agent_metrics = read_agent_metrics(conn, str(episode_id))
            agent_metrics_result = filter_agent_metrics(raw_agent_metrics)

            policy_agent_counts = aggregate_policy_agent_counts(agent_policy_map)
            policy_metrics_agg = aggregate_policy_metrics(agent_metrics_result, agent_policy_map)

            policy_versions = list(policy_agent_counts.items())
            policy_metrics_list = [
                (pv_id, metric_name, value)
                for pv_id, metrics in policy_metrics_agg.items()
                for metric_name, value in metrics.items()
            ]

            await episode_queries.record_episode(
                id=episode_id,
                data_uri=s3_uri,
                replay_url=replay_url,
                attributes=attributes,
                eval_task_id=eval_task_id,
                thumbnail_url=thumbnail_url,
                tags=tags,
                policy_versions=policy_versions,
                policy_metrics=policy_metrics_list,
                agent_policies=agent_policy_map,
                agent_metrics=agent_metrics_result,
            )

            job_id_tag = dict(tags).get("job_id")
            if job_id_tag:
                try:
                    job_uuid = uuid.UUID(job_id_tag)
                except (ValueError, AttributeError):
                    logger.warning("Invalid job_id tag %r for episode %s", job_id_tag, episode_id)
                else:
                    await episode_queries.link_episode_job(episode_id, job_uuid)

            episodes_created += 1

        conn.close()

        return BulkEpisodeUploadResponse(episodes_created=episodes_created, duckdb_s3_uri=s3_uri)

    @router.get("/policies")
    @timed_http_handler
    async def get_policies(
        user: AuthContext | None = OWNER_OPTIONAL_AUTH,
        name_exact: Optional[str] = None,
        name_fuzzy: Optional[str] = None,
        mine: bool = Query(default=False),
        limit: int = 50,
        offset: int = 0,
        sort: Literal["created_at", "latest_version_created_at"] = Query(default="created_at"),
    ) -> PoliciesResponse:
        if mine and not user:
            raise HTTPException(status_code=401, detail="Authentication required for mine=true")
        filter_visibility = not can_access_team_routes(user)
        policies, total_count = await policy_queries.get_policies(
            name_exact=name_exact,
            name_fuzzy=name_fuzzy,
            user_id=user.id if mine and user else None,
            limit=limit,
            offset=offset,
            sort=sort,
            visible_to_user_id=user.id if user else None,
            filter_visibility=filter_visibility,
        )
        entries = [
            PolicyRow.from_model(
                row.policy,
                row.version_count,
                latest_version_id=row.latest_version_id,
                latest_version=row.latest_version,
                latest_version_created_at=row.latest_version_created_at,
            )
            for row in policies
        ]
        await fill_user_data(entries, current_user=user)
        return PoliciesResponse(entries=entries, total_count=total_count)

    @router.get("/policy-versions/{policy_version_id}")
    @timed_http_handler
    async def get_policy_version_detail(
        policy_version_id: uuid.UUID,
        user: AuthContext | None = OWNER_OPTIONAL_AUTH,
    ) -> PolicyVersionRow:
        include_internal = can_access_team_routes(user)
        filter_visibility = not include_internal
        pv = await policy_queries.get_policy_version_with_name(
            policy_version_id,
            visible_to_user_id=user.id if user else None,
            filter_visibility=filter_visibility,
        )
        if pv is None:
            raise HTTPException(status_code=404, detail=f"Policy version {policy_version_id} not found")
        row = PolicyVersionRow.from_model(pv, include_internal=include_internal)
        await fill_user_data([row], current_user=user)
        return row

    @router.get("/policy-versions")
    @timed_http_handler
    async def get_policy_versions(
        user: AuthContext | None = OWNER_OPTIONAL_AUTH,
        name_exact: Optional[str] = None,
        name_fuzzy: Optional[str] = None,
        version: Optional[int] = None,
        policy_version_ids: Optional[list[str]] = Query(default=None),
        policy_id: Optional[uuid.UUID] = None,
        player_id: PlayerId | None = None,
        include_unbound_player: bool = Query(default=False),
        mine: bool = Query(default=False),
        limit: int = 50,
        offset: int = 0,
    ) -> PolicyVersionsResponse:
        if mine and not user:
            raise HTTPException(status_code=401, detail="Authentication required for mine=true")
        pv_uuids = [uuid.UUID(pv_id) for pv_id in policy_version_ids] if policy_version_ids else None
        include_internal = can_access_team_routes(user)
        filter_visibility = not include_internal
        versions, total_count = await policy_queries.get_policy_versions(
            name_exact=name_exact,
            name_fuzzy=name_fuzzy,
            version=version,
            policy_version_ids=pv_uuids,
            policy_id=policy_id,
            user_id=user.id if mine and user else None,
            player_id=player_id,
            include_unbound_player=include_unbound_player,
            limit=limit,
            offset=offset,
            visible_to_user_id=user.id if user else None,
            filter_visibility=filter_visibility,
        )
        entries = [PolicyVersionRow.from_model(pv, include_internal=include_internal) for pv in versions]
        await fill_user_data(entries, current_user=user)
        return PolicyVersionsResponse(entries=entries, total_count=total_count)

    @router.get("/policy-search")
    @exclude_from_public_docs
    @timed_http_handler
    async def search_policy_versions(
        user: AuthContext | None = OWNER_OPTIONAL_AUTH,
        q: str = Query(default=""),
        mine: bool = Query(default=False),
        limit: int = Query(default=20, ge=1, le=100),
        offset: int = Query(default=0, ge=0),
        latest_per_policy: bool = Query(default=False),
        player_id: PlayerId | None = None,
        include_unbound_player: bool = Query(default=False),
    ) -> PolicyVersionsResponse:
        if mine and not user:
            raise HTTPException(status_code=401, detail="Authentication required for mine=true")
        name_query, version = _parse_policy_search_query(q)
        include_internal = can_access_team_routes(user)
        if not mine and not include_internal:
            raise HTTPException(status_code=403, detail="Searching other users' policies requires Softmax access")
        filter_visibility = not include_internal
        versions, total_count = await policy_queries.get_policy_versions(
            name_fuzzy=name_query or None,
            version=version,
            user_id=user.id if mine and user else None,
            player_id=player_id,
            include_unbound_player=include_unbound_player,
            limit=limit,
            offset=offset,
            visible_to_user_id=user.id if user else None,
            filter_visibility=filter_visibility,
            latest_per_policy=latest_per_policy,
        )
        entries = [PolicyVersionRow.from_model(pv, include_internal=include_internal) for pv in versions]
        await fill_user_data(entries, current_user=user)
        return PolicyVersionsResponse(entries=entries, total_count=total_count)

    @router.post("/episodes/query")
    @timed_http_handler
    async def query_episodes(
        request: EpisodeQueryRequest,
        _user: None = PUBLIC_AUTH,
    ) -> EpisodeQueryResponse:
        episodes = await episode_queries.get_episodes(
            primary_policy_version_ids=request.primary_policy_version_ids,
            episode_ids=request.episode_ids,
            tag_filters=request.tag_filters,
            limit=request.limit,
            offset=request.offset,
        )
        return EpisodeQueryResponse(episodes=episodes)

    return router
