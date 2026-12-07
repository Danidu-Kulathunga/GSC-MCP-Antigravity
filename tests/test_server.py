"""Unit tests for the Google Search Console MCP server."""

from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from googleapiclient.errors import HttpError

from gsc_mcp import auth, server


def _make_http_error(status: int, message: str) -> HttpError:
    resp = SimpleNamespace(status=status, reason="Error")
    content = json.dumps({"error": {"message": message}}).encode("utf-8")
    return HttpError(resp=resp, content=content)


def test_get_scopes_defaults_to_readonly(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GSC_READONLY", raising=False)
    assert auth.get_scopes() == [auth.READONLY_SCOPE]

    monkeypatch.setenv("GSC_READONLY", "false")
    assert auth.get_scopes() == [auth.FULL_SCOPE]


def test_get_credentials_raises_when_unconfigured(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    monkeypatch.delenv("GSC_SERVICE_ACCOUNT_FILE", raising=False)
    monkeypatch.delenv("GOOGLE_APPLICATION_CREDENTIALS", raising=False)
    monkeypatch.setenv("GSC_OAUTH_TOKEN_FILE", str(tmp_path / "missing.json"))

    with pytest.raises(RuntimeError, match="No Google Search Console credentials"):
        auth.get_credentials()


def test_get_credentials_missing_service_account_file(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    monkeypatch.setenv("GSC_SERVICE_ACCOUNT_FILE", str(tmp_path / "nope.json"))
    with pytest.raises(FileNotFoundError, match="Service account file not found"):
        auth.get_credentials()


def test_get_credentials_service_account(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    sa_file = tmp_path / "sa.json"
    sa_file.write_text("{}", encoding="utf-8")
    monkeypatch.setenv("GSC_SERVICE_ACCOUNT_FILE", str(sa_file))

    with patch(
        "gsc_mcp.auth.service_account.Credentials.from_service_account_file"
    ) as mock_from_sa:
        mock_from_sa.return_value = "sa-creds"
        creds = auth.get_credentials()

    assert creds == "sa-creds"
    mock_from_sa.assert_called_once_with(str(sa_file), scopes=[auth.READONLY_SCOPE])


def test_list_sites_and_get_site() -> None:
    mock_service = MagicMock()
    mock_service.sites.return_value.list.return_value.execute.return_value = {
        "siteEntry": [
            {"siteUrl": "https://example.com/", "permissionLevel": "siteOwner"}
        ]
    }
    mock_service.sites.return_value.get.return_value.execute.return_value = {
        "siteUrl": "https://example.com/",
        "permissionLevel": "siteOwner",
    }

    with patch("gsc_mcp.server.get_search_console_service", return_value=mock_service):
        listed = server.list_sites()
        fetched = server.get_site("https://example.com/")

    assert listed["count"] == 1
    assert listed["sites"][0]["siteUrl"] == "https://example.com/"
    assert fetched["permissionLevel"] == "siteOwner"


def test_query_search_analytics_defaults_and_options() -> None:
    mock_service = MagicMock()
    mock_service.searchanalytics.return_value.query.return_value.execute.return_value = {
        "rows": [{"keys": ["cleenex"], "clicks": 120, "impressions": 1000}],
        "responseAggregationType": "byProperty",
    }

    with patch("gsc_mcp.server.get_search_console_service", return_value=mock_service):
        result = server.query_search_analytics("https://example.com/")

    assert result["row_count"] == 1
    assert result["dimensions"] == ["query"]
    assert result["response_aggregation_type"] == "byProperty"

    call_kwargs = mock_service.searchanalytics.return_value.query.call_args.kwargs
    assert call_kwargs["siteUrl"] == "https://example.com/"
    assert call_kwargs["body"]["dimensions"] == ["query"]
    assert call_kwargs["body"]["rowLimit"] == 25


def test_query_search_analytics_validation() -> None:
    with pytest.raises(ValueError, match="row_limit"):
        server.query_search_analytics("https://example.com/", row_limit=0)

    with pytest.raises(ValueError, match="start_row"):
        server.query_search_analytics("https://example.com/", start_row=-1)


def test_inspect_url() -> None:
    mock_service = MagicMock()
    mock_service.urlInspection.return_value.index.return_value.inspect.return_value.execute.return_value = {
        "inspectionResult": {
            "indexStatusResult": {"verdict": "PASS", "coverageState": "Submitted and indexed"}
        }
    }

    with patch("gsc_mcp.server.get_search_console_service", return_value=mock_service):
        res = server.inspect_url("https://example.com/", "https://example.com/page")

    assert res["indexStatusResult"]["verdict"] == "PASS"


def test_sitemaps_tools() -> None:
    mock_service = MagicMock()
    mock_service.sitemaps.return_value.list.return_value.execute.return_value = {
        "sitemap": [{"path": "https://example.com/sitemap.xml"}]
    }
    mock_service.sitemaps.return_value.get.return_value.execute.return_value = {
        "path": "https://example.com/sitemap.xml",
        "isPending": False,
    }

    with patch("gsc_mcp.server.get_search_console_service", return_value=mock_service):
        listed = server.list_sitemaps("https://example.com/")
        got = server.get_sitemap("https://example.com/", "https://example.com/sitemap.xml")
        sub = server.submit_sitemap("https://example.com/", "https://example.com/sitemap.xml")
        deleted = server.delete_sitemap("https://example.com/", "https://example.com/sitemap.xml")

    assert listed["count"] == 1
    assert got["isPending"] is False
    assert sub["status"] == "submitted"
    assert deleted["status"] == "deleted"


def test_http_error_is_formatted() -> None:
    mock_service = MagicMock()
    mock_service.sites.return_value.list.return_value.execute.side_effect = (
        _make_http_error(403, "User does not have sufficient permission")
    )

    with patch("gsc_mcp.server.get_search_console_service", return_value=mock_service):
        with pytest.raises(RuntimeError, match="HTTP 403.*sufficient permission"):
            server.list_sites()


def test_write_tools_hidden_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GSC_READONLY", raising=False)
    srv = server.create_server()
    tool_names = {t.name for t in asyncio.run(srv.list_tools())}
    assert tool_names == {
        "list_sites",
        "get_site",
        "query_search_analytics",
        "inspect_url",
        "list_sitemaps",
        "get_sitemap",
    }
    assert "submit_sitemap" not in tool_names
    assert "delete_sitemap" not in tool_names


def test_write_tools_exposed_when_readonly_disabled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GSC_READONLY", "false")
    srv = server.create_server()
    tool_names = {t.name for t in asyncio.run(srv.list_tools())}
    assert {"submit_sitemap", "delete_sitemap"}.issubset(tool_names)
    assert len(tool_names) == 8
