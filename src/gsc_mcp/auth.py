"""Authentication helpers for the Google Search Console MCP server."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
from typing import Any

from google.auth.transport.requests import Request
from google.oauth2 import service_account
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

READONLY_SCOPE = "https://www.googleapis.com/auth/webmasters.readonly"
FULL_SCOPE = "https://www.googleapis.com/auth/webmasters"


def is_readonly() -> bool:
    """Return True unless GSC_READONLY is explicitly disabled."""
    readonly = os.environ.get("GSC_READONLY", "true").strip().lower()
    return readonly not in {"false", "0", "no"}


def get_scopes() -> list[str]:
    """Return the OAuth/Service-Account scopes based on GSC_READONLY."""
    return [READONLY_SCOPE] if is_readonly() else [FULL_SCOPE]


def get_credentials() -> Any:
    """Load Google credentials from a Service Account file or cached OAuth token."""
    scopes = get_scopes()

    sa_file = os.environ.get("GSC_SERVICE_ACCOUNT_FILE") or os.environ.get(
        "GOOGLE_APPLICATION_CREDENTIALS"
    )
    if sa_file:
        sa_path = Path(sa_file).expanduser()
        if not sa_path.is_file():
            raise FileNotFoundError(
                f"Service account file not found at: {sa_path}"
            )
        return service_account.Credentials.from_service_account_file(
            str(sa_path), scopes=scopes
        )

    token_path = Path(
        os.environ.get("GSC_OAUTH_TOKEN_FILE", ".gsc_token.json")
    ).expanduser()
    if token_path.is_file():
        creds = Credentials.from_authorized_user_file(str(token_path), scopes)
        if creds.valid:
            return creds
        if creds.expired and creds.refresh_token:
            creds.refresh(Request())
            token_path.write_text(creds.to_json(), encoding="utf-8")
            return creds
        raise RuntimeError(
            f"OAuth token at {token_path} is invalid and cannot be refreshed. "
            "Re-run `gsc-mcp-auth` to re-authenticate."
        )

    raise RuntimeError(
        "No Google Search Console credentials configured. "
        "Set GSC_SERVICE_ACCOUNT_FILE (or GOOGLE_APPLICATION_CREDENTIALS) to a "
        "service account JSON key, or run `gsc-mcp-auth` with "
        "GSC_OAUTH_CLIENT_SECRETS to generate an OAuth token."
    )


def get_search_console_service() -> Any:
    """Build and return an authenticated Google Search Console API v1 client."""
    creds = get_credentials()
    return build(
        "searchconsole",
        "v1",
        credentials=creds,
        cache_discovery=False,
    )


def run_oauth_cli(argv: list[str] | None = None) -> None:
    """Run an interactive OAuth 2.0 flow and save the resulting token JSON."""
    parser = argparse.ArgumentParser(
        description="Authenticate with Google Search Console via OAuth 2.0."
    )
    parser.add_argument(
        "--client-secrets",
        default=os.environ.get("GSC_OAUTH_CLIENT_SECRETS", "client_secret.json"),
        help="Path to OAuth client_secret.json (env: GSC_OAUTH_CLIENT_SECRETS).",
    )
    parser.add_argument(
        "--token-file",
        default=os.environ.get("GSC_OAUTH_TOKEN_FILE", ".gsc_token.json"),
        help="Where to write the token JSON (env: GSC_OAUTH_TOKEN_FILE).",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=0,
        help="Local redirect server port (0 picks an available port).",
    )
    args = parser.parse_args(argv)

    secrets_path = Path(args.client_secrets).expanduser()
    if not secrets_path.is_file():
        raise SystemExit(f"Client secrets file not found: {secrets_path}")

    flow = InstalledAppFlow.from_client_secrets_file(
        str(secrets_path), scopes=get_scopes()
    )
    creds = flow.run_local_server(port=args.port)

    token_path = Path(args.token_file).expanduser()
    token_path.parent.mkdir(parents=True, exist_ok=True)
    token_path.write_text(creds.to_json(), encoding="utf-8")
    print(f"Saved OAuth token to {token_path}")
