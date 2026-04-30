from typing import Any, Type, TypeVar

import httpx
from pydantic import BaseModel, TypeAdapter

from metta.common.util.constants import PROD_STATS_SERVER_URI
from softmax.token_storage import TokenKind, load_token

T = TypeVar("T")


class WhoAmIResponse(BaseModel):
    user_email: str
    subject_type: str = "anonymous"
    subject_id: str | None = None
    owner_user_id: str | None = None
    is_softmax_admin: bool = False


class NotAuthenticatedError(Exception):
    pass


class BaseAppBackendClient:
    def __init__(self, backend_url: str = PROD_STATS_SERVER_URI, machine_token: str | None = None) -> None:
        self._http_client = httpx.Client(
            base_url=backend_url,
            timeout=30.0,
        )

        self._machine_token = machine_token or load_token(token_kind=TokenKind.OBSERVATORY, server=backend_url)

    def __enter__(self):
        return self

    def __exit__(self, exc_type: type[BaseException] | None, exc_val: BaseException | None, exc_tb: Any) -> None:
        self.close()

    def close(self):
        self._http_client.close()

    def _auth_headers(self) -> dict[str, str]:
        if self._machine_token is None:
            return {}
        return {"Authorization": f"Bearer {self._machine_token}"}

    def _make_request(self, response_type: Type[T], method: str, url: str, **kwargs) -> T:
        response = self._http_client.request(method, url, headers=self._auth_headers(), **kwargs)
        response.raise_for_status()
        return TypeAdapter(response_type).validate_python(response.json())

    def _validate_authenticated(self) -> str:
        auth_user = self._make_request(WhoAmIResponse, "GET", "/whoami")
        if auth_user.subject_type == "anonymous" or auth_user.owner_user_id is None:
            raise NotAuthenticatedError(f"Not authenticated. User: {auth_user.user_email}")
        return auth_user.owner_user_id
