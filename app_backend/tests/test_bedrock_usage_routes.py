from unittest.mock import MagicMock, patch

import pytest

from metta.app_backend.routes.bedrock_usage_routes import _cache

MOCK_ATHENA_ROWS = {
    "ResultSet": {
        "Rows": [
            {
                "Data": [
                    {"VarCharValue": "user_arn"},
                    {"VarCharValue": "model_id"},
                    {"VarCharValue": "invocations"},
                    {"VarCharValue": "input_tokens"},
                    {"VarCharValue": "cache_read_tokens"},
                    {"VarCharValue": "cache_write_tokens"},
                    {"VarCharValue": "output_tokens"},
                ]
            },
            {
                "Data": [
                    {"VarCharValue": "arn:aws:sts::123:assumed-role/dev/alice@example.com"},
                    {"VarCharValue": "anthropic.claude-sonnet-4-20250514-v1:0"},
                    {"VarCharValue": "42"},
                    {"VarCharValue": "10000"},
                    {"VarCharValue": "500"},
                    {"VarCharValue": "200"},
                    {"VarCharValue": "3000"},
                ]
            },
            {
                "Data": [
                    {"VarCharValue": "arn:aws:sts::123:assumed-role/dev/bob@example.com"},
                    {"VarCharValue": "anthropic.claude-haiku-4-5-20251001-v1:0"},
                    {"VarCharValue": "10"},
                    {"VarCharValue": "2000"},
                    {"VarCharValue": "0"},
                    {"VarCharValue": "0"},
                    {"VarCharValue": "800"},
                ]
            },
        ]
    }
}


def _make_athena_mock(pages=None):
    """Create a mock boto3 Athena client. If pages is given, simulate multi-page results."""
    client = MagicMock()
    client.start_query_execution.return_value = {"QueryExecutionId": "qid-123"}
    client.get_query_execution.return_value = {"QueryExecution": {"Status": {"State": "SUCCEEDED"}}}
    if pages is None:
        client.get_query_results.return_value = MOCK_ATHENA_ROWS
    else:
        client.get_query_results.side_effect = pages
    return client


@pytest.fixture(autouse=True)
def _clear_cache():
    """Clear the module-level cache between tests."""

    _cache.clear()
    yield
    _cache.clear()


@pytest.mark.asyncio
async def test_bedrock_usage_returns_rows(test_client, softmax_headers):
    mock_client = _make_athena_mock()
    with patch("metta.app_backend.routes.bedrock_usage_routes.boto3") as mock_boto3:
        mock_boto3.client.return_value = mock_client
        response = test_client.get("/admin/bedrock-usage?period=day", headers=softmax_headers)

    assert response.status_code == 200
    body = response.json()
    assert body["period"] == "day"
    assert len(body["rows"]) == 2
    assert body["rows"][0]["user_arn"] == "arn:aws:sts::123:assumed-role/dev/alice@example.com"
    assert body["rows"][0]["invocations"] == 42
    assert body["rows"][1]["output_tokens"] == 800


@pytest.mark.asyncio
async def test_bedrock_usage_requires_auth(test_client, regular_headers):
    response = test_client.get("/admin/bedrock-usage", headers=regular_headers)
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_bedrock_usage_cache_hit(test_client, softmax_headers):
    mock_client = _make_athena_mock()
    with patch("metta.app_backend.routes.bedrock_usage_routes.boto3") as mock_boto3:
        mock_boto3.client.return_value = mock_client
        test_client.get("/admin/bedrock-usage?period=week", headers=softmax_headers)
        test_client.get("/admin/bedrock-usage?period=week", headers=softmax_headers)

    # Athena should only be called once — second request hits cache
    mock_client.start_query_execution.assert_called_once()


@pytest.mark.asyncio
async def test_bedrock_usage_paginates_results(test_client, softmax_headers):
    page1 = {
        "ResultSet": {
            "Rows": [
                {
                    "Data": [
                        {"VarCharValue": "user_arn"},
                        {"VarCharValue": "model_id"},
                        {"VarCharValue": "invocations"},
                        {"VarCharValue": "input_tokens"},
                        {"VarCharValue": "cache_read_tokens"},
                        {"VarCharValue": "cache_write_tokens"},
                        {"VarCharValue": "output_tokens"},
                    ]
                },
                {
                    "Data": [
                        {"VarCharValue": "arn:aws:sts::123:assumed-role/dev/alice@example.com"},
                        {"VarCharValue": "model-a"},
                        {"VarCharValue": "10"},
                        {"VarCharValue": "100"},
                        {"VarCharValue": "0"},
                        {"VarCharValue": "0"},
                        {"VarCharValue": "50"},
                    ]
                },
            ]
        },
        "NextToken": "page2-token",
    }
    page2 = {
        "ResultSet": {
            "Rows": [
                {
                    "Data": [
                        {"VarCharValue": "arn:aws:sts::123:assumed-role/dev/bob@example.com"},
                        {"VarCharValue": "model-b"},
                        {"VarCharValue": "5"},
                        {"VarCharValue": "50"},
                        {"VarCharValue": "0"},
                        {"VarCharValue": "0"},
                        {"VarCharValue": "25"},
                    ]
                },
            ]
        },
    }
    mock_client = _make_athena_mock(pages=[page1, page2])
    with patch("metta.app_backend.routes.bedrock_usage_routes.boto3") as mock_boto3:
        mock_boto3.client.return_value = mock_client
        response = test_client.get("/admin/bedrock-usage?period=all", headers=softmax_headers)

    assert response.status_code == 200
    rows = response.json()["rows"]
    assert len(rows) == 2
    assert rows[0]["user_arn"].endswith("alice@example.com")
    assert rows[1]["user_arn"].endswith("bob@example.com")
    assert mock_client.get_query_results.call_count == 2
