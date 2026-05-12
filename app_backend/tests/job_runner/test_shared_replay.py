import gzip
from io import BytesIO
from types import SimpleNamespace
from uuid import uuid4

from metta.app_backend.job_runner import shared


def _replay_string(value: str) -> bytes:
    encoded = value.encode()
    return len(encoded).to_bytes(2, "little") + encoded


def _bitworld_replay_bytes() -> bytes:
    return (
        b"BITWORLD"
        + (3).to_bytes(2, "little")
        + _replay_string("among_them")
        + _replay_string("1")
        + (0).to_bytes(8, "little")
        + _replay_string("{}")
        + bytes([3])
        + (0).to_bytes(4, "little")
        + bytes([0])
        + _replay_string("player-0")
        + (0).to_bytes(2, "little", signed=True)
        + _replay_string("token-0")
        + bytes([1])
        + (1).to_bytes(4, "little")
        + (17).to_bytes(8, "little")
    )


class FakeS3:
    def __init__(self, replay_body: bytes | None = None) -> None:
        self.copies: list[dict] = []
        self.gets: list[dict] = []
        self.puts: list[dict] = []
        self.replay_body = replay_body if replay_body is not None else _bitworld_replay_bytes()

    def head_object(self, **_kwargs):
        return {}

    def get_object(self, **kwargs):
        self.gets.append(kwargs)
        return {"Body": BytesIO(self.replay_body)}

    def copy_object(self, **kwargs):
        self.copies.append(kwargs)
        return {}

    def put_object(self, **kwargs):
        self.puts.append(kwargs)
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
    assert s3.gets == [
        {
            "Bucket": "eval-bucket",
            "Key": f"jobs/{job_id}/replay.json.z",
        }
    ]
    assert s3.puts == [
        {
            "Bucket": "softmax-public",
            "Key": f"bitworld/among_them/replays/{job_id}.rep",
            "Body": _bitworld_replay_bytes(),
            "ContentType": "application/octet-stream",
        }
    ]


def test_copy_replay_to_public_decompresses_coworld_bitworld_replay(monkeypatch) -> None:
    job_id = uuid4()
    s3 = FakeS3(gzip.compress(_bitworld_replay_bytes()))
    monkeypatch.setattr(
        shared,
        "get_dispatch_config",
        lambda: SimpleNamespace(EVAL_S3_BUCKET="eval-bucket", LOCAL_DEV=False, S3_PRESIGNED_ENDPOINT=None),
    )
    monkeypatch.setattr(shared, "get_s3_client", lambda: s3)

    shared.copy_replay_to_public(job_id, game_engine="bitworld")

    assert s3.puts[0]["Body"] == _bitworld_replay_bytes()


def test_copy_replay_to_public_rejects_invalid_bitworld_replay(monkeypatch) -> None:
    job_id = uuid4()
    s3 = FakeS3(b"not a bitworld replay")
    monkeypatch.setattr(
        shared,
        "get_dispatch_config",
        lambda: SimpleNamespace(EVAL_S3_BUCKET="eval-bucket", LOCAL_DEV=False, S3_PRESIGNED_ENDPOINT=None),
    )
    monkeypatch.setattr(shared, "get_s3_client", lambda: s3)

    replay_uri = shared.copy_replay_to_public(job_id, game_engine="bitworld")

    assert replay_uri is None
    assert s3.puts == []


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
