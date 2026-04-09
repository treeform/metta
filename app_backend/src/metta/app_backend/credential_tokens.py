import base64
import hashlib
import secrets

from metta.app_backend.models.credentials import CredentialTokenPrefix


def validate_token_prefix(value: str) -> CredentialTokenPrefix:
    try:
        return CredentialTokenPrefix(value)
    except ValueError as e:
        raise ValueError(
            f"Invalid token_prefix: {value!r}. Must be one of: {', '.join(e.value for e in CredentialTokenPrefix)}"
        ) from e


def parse_token_prefix(user_token: str) -> tuple[CredentialTokenPrefix, str]:
    """
    Generates a (prefix, token) tuple where prefix
    has been validated against CredentialTokenPrefix.
    """
    # token may contain more than one _
    [prefix, *token] = user_token.split("_")
    return (validate_token_prefix(prefix + "_"), "_".join(token))


def generate_token_preview(user_token: str) -> str:
    (prefix, token) = parse_token_prefix(user_token)
    return f"{prefix}....{token[-5:]}"


def generate_token_pair(prefix: CredentialTokenPrefix = CredentialTokenPrefix.USER) -> tuple[str, str]:
    """
    Generates a (token, hashed_token) key pair. Hashed tokens are stored in
    the database, token is returned for one-time sharing to the caller.

    Args:
        prefix: CredentialTokenPrefix (default="usr_"), a prefix that must end with _
    """
    validate_token_prefix(prefix)
    raw = secrets.token_bytes(32)  # 256bit
    b64_encoded = base64.urlsafe_b64encode(raw).decode()
    token = f"{prefix}{b64_encoded}"
    hashed_token = hashlib.sha256(raw).hexdigest()
    return (token, hashed_token)


def get_token_hash(user_token: str) -> str:
    """
    Generate a SHA256
    """
    (_, token) = parse_token_prefix(user_token)
    b64_decoded = base64.urlsafe_b64decode(token)
    return hashlib.sha256(b64_decoded).hexdigest()


def compare_tokens(given: str, stored: str) -> bool:
    """
    Compares an un-hashed, prefixed token with a token
    that is stored in the db (hashed and unprefixed)

    Raises if:
        - Token prefix is not a known prefix
        - Encode/Decode/Hash fails
    """
    return get_token_hash(given) == stored
