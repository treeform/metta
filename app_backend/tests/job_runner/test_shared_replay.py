from types import SimpleNamespace
from uuid import uuid4

from metta.app_backend.job_runner import shared


class FakeS3:
    def __init__(self) -> None:
        self.copies: list[dict] = []

    def head_object(self, **_kwargs):
        return {}

    def copy_object(self, **kwargs):
        self.copies.append(kwargs)
        return {}


def test_copy_replay_to_public_uses_mettagrid_replay_layout(monkeypatch) -> None:
    job_id = uuid4()
    s3 = FakeS3()
    monkeypatch.setattr(
        shared,
        "get_dispatch_config",
        lambda: SimpleNamespace(EVAL_S3_BUCKET="eval-bucket", LOCAL_DEV=False, S3_PRESIGNED_ENDPOINT=None),
    )
    monkeypatch.setattr(shared, "get_s3_client", lambda: s3)

    replay_uri = shared.copy_replay_to_public(job_id, game_engine="mettagrid")

    assert replay_uri == f"s3://softmax-public/replays/{job_id}.json.z"
    assert s3.copies == [
        {
            "Bucket": "softmax-public",
            "Key": f"replays/{job_id}.json.z",
            "CopySource": {"Bucket": "eval-bucket", "Key": f"jobs/{job_id}/replay.json.z"},
            "MetadataDirective": "COPY",
        }
    ]


def test_copy_replay_to_public_uses_bitworld_replay_layout(monkeypatch) -> None:
    job_id = uuid4()
    s3 = FakeS3()
    monkeypatch.setattr(
        shared,
        "get_dispatch_config",
        lambda: SimpleNamespace(EVAL_S3_BUCKET="eval-bucket", LOCAL_DEV=False, S3_PRESIGNED_ENDPOINT=None),
    )
    monkeypatch.setattr(shared, "get_s3_client", lambda: s3)

    replay_uri = shared.copy_replay_to_public(job_id, game_engine="bitworld")

    assert replay_uri == f"https://softmax-public.s3.us-east-1.amazonaws.com/bitworld/among_them/replays/{job_id}.rep"
    assert s3.copies == [
        {
            "Bucket": "softmax-public",
            "Key": f"bitworld/among_them/replays/{job_id}.rep",
            "CopySource": {"Bucket": "eval-bucket", "Key": f"jobs/{job_id}/replay.json.z"},
            "MetadataDirective": "COPY",
        }
    ]


def test_copy_replay_to_public_uses_localstack_public_url_in_local_dev(monkeypatch) -> None:
    job_id = uuid4()
    s3 = FakeS3()
    monkeypatch.setattr(
        shared,
        "get_dispatch_config",
        lambda: SimpleNamespace(
            EVAL_S3_BUCKET="eval-bucket",
            LOCAL_DEV=True,
            S3_PRESIGNED_ENDPOINT="http://host.docker.internal:4566",
        ),
    )
    monkeypatch.setattr(shared, "get_s3_client", lambda: s3)

    replay_uri = shared.copy_replay_to_public(job_id, game_engine="mettagrid")

    assert replay_uri == f"http://host.docker.internal:4566/softmax-public/replays/{job_id}.json.z"
