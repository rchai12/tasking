import secrets

from docket import domain
from docket.keychain import SecretMissing, get_secret, set_secret

CLIENTS = domain.API_CLIENTS + domain.MCP_CLIENTS
_ALREADY_SUFFIX = " already has a token; use --replace to issue a new one."
ALREADY_MESSAGE = domain.EMAIL_CLIENT + _ALREADY_SUFFIX
UNKNOWN_CLIENT_MESSAGE = f"Clients are: {', '.join(CLIENTS)}."


class ClientError(Exception):
    pass


def token_name(client: str) -> str:
    return f"client.{client}"


def issue_token(client: str, *, replace: bool = False) -> str:
    if client not in CLIENTS:
        raise ClientError(UNKNOWN_CLIENT_MESSAGE)
    name = token_name(client)
    if not replace:
        try:
            get_secret(name)
        except SecretMissing:
            pass
        else:
            raise ClientError(client + _ALREADY_SUFFIX)
    token = secrets.token_urlsafe(32)
    set_secret(name, token)
    return token


def client_tokens() -> dict[str, str]:
    found: dict[str, str] = {}
    for client in domain.API_CLIENTS:
        try:
            found[get_secret(token_name(client))] = client
        except SecretMissing:
            continue
    return found


def mcp_token() -> str | None:
    try:
        return get_secret(token_name(domain.HERMES_CLIENT))
    except SecretMissing:
        return None
