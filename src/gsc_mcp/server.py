"""MCP server exposing Google Search Console tools over stdio."""

from __future__ import annotations

import json
from datetime import date, timedelta
from typing import Any

from googleapiclient.errors import HttpError
from mcp.server.mcpserver import MCPServer

from gsc_mcp.auth import get_search_console_service, is_readonly


def _default_date_range(
    start_date: str | None, end_date: str | None
) -> tuple[str, str]:
    """Return (start_date, end_date) in YYYY-MM-DD, defaulting to last 28 days."""
    today = date.today()
    resolved_end = end_date or (today - timedelta(days=3)).isoformat()
    resolved_start = start_date or (today - timedelta(days=30)).isoformat()
    return resolved_start, resolved_end


def _format_http_error(err: HttpError) -> str:
    """Extract a readable message from a Google API HttpError."""
    status = getattr(err.resp, "status", "unknown")
    try:
        payload = json.loads(err.content.decode("utf-8"))
        message = payload.get("error", {}).get("message", str(err))
    except Exception:
        message = str(err)
    return f"Google Search Console API error (HTTP {status}): {message}"


def list_sites() -> dict[str, Any]:
    """List all verified Google Search Console properties and permission levels."""
    service = get_search_console_service()
    try:
        response = service.sites().list().execute()
    except HttpError as err:
        raise RuntimeError(_format_http_error(err)) from err
    entries = response.get("siteEntry", [])
    return {"sites": entries, "count": len(entries)}


def get_site(site_url: str) -> dict[str, Any]:
    """Get metadata and permission level for a specific Search Console property.

    Args:
        site_url: Property URL (e.g., 'https://example.com/' or 'sc-domain:example.com').
    """
    service = get_search_console_service()
    try:
        return service.sites().get(siteUrl=site_url).execute()
    except HttpError as err:
        raise RuntimeError(_format_http_error(err)) from err


def query_search_analytics(
    site_url: str,
    start_date: str | None = None,
    end_date: str | None = None,
    dimensions: list[str] | None = None,
    search_type: str = "web",
    row_limit: int = 25,
    start_row: int = 0,
    dimension_filter_groups: list[dict[str, Any]] | None = None,
    aggregation_type: str | None = None,
    data_state: str | None = None,
) -> dict[str, Any]:
    """Query Search Console search analytics (clicks, impressions, CTR, position).

    Args:
        site_url: Property URL (e.g., 'https://example.com/' or 'sc-domain:example.com').
        start_date: Start date in YYYY-MM-DD (defaults to 30 days ago).
        end_date: End date in YYYY-MM-DD (defaults to 3 days ago).
        dimensions: Dimensions to group by: 'query', 'page', 'country', 'device',
            'date', or 'searchAppearance'. Defaults to ['query'].
        search_type: 'web', 'image', 'video', 'news', 'discover', or 'googleNews'.
        row_limit: Maximum rows to return (1 to 25000, default 25).
        start_row: Zero-based row offset for pagination.
        dimension_filter_groups: Optional list of GSC dimensionFilterGroups objects.
        aggregation_type: Optional 'auto', 'byPage', 'byProperty', or 'byNewsShowcasePanel'.
        data_state: Optional 'final' or 'all' (includes fresh/preliminary data).
    """
    if not 1 <= row_limit <= 25000:
        raise ValueError("row_limit must be between 1 and 25000.")
    if start_row < 0:
        raise ValueError("start_row must be >= 0.")

    resolved_start, resolved_end = _default_date_range(start_date, end_date)
    body: dict[str, Any] = {
        "startDate": resolved_start,
        "endDate": resolved_end,
        "dimensions": dimensions if dimensions is not None else ["query"],
        "type": search_type,
        "rowLimit": row_limit,
        "startRow": start_row,
    }
    if dimension_filter_groups is not None:
        body["dimensionFilterGroups"] = dimension_filter_groups
    if aggregation_type is not None:
        body["aggregationType"] = aggregation_type
    if data_state is not None:
        body["dataState"] = data_state

    service = get_search_console_service()
    try:
        response = (
            service.searchanalytics()
            .query(siteUrl=site_url, body=body)
            .execute()
        )
    except HttpError as err:
        raise RuntimeError(_format_http_error(err)) from err

    rows = response.get("rows", [])
    return {
        "site_url": site_url,
        "start_date": resolved_start,
        "end_date": resolved_end,
        "dimensions": body["dimensions"],
        "row_count": len(rows),
        "rows": rows,
        "response_aggregation_type": response.get("responseAggregationType"),
    }


def inspect_url(
    site_url: str,
    inspection_url: str,
    language_code: str = "en-US",
) -> dict[str, Any]:
    """Inspect the Google index status of a specific URL within a property.

    Args:
        site_url: Property URL (e.g., 'https://example.com/' or 'sc-domain:example.com').
        inspection_url: Full URL to inspect (must belong to site_url).
        language_code: BCP-47 language code for issue descriptions (default 'en-US').
    """
    service = get_search_console_service()
    body = {
        "inspectionUrl": inspection_url,
        "siteUrl": site_url,
        "languageCode": language_code,
    }
    try:
        response = service.urlInspection().index().inspect(body=body).execute()
    except HttpError as err:
        raise RuntimeError(_format_http_error(err)) from err
    return response.get("inspectionResult", response)


def list_sitemaps(
    site_url: str,
    sitemap_index: str | None = None,
) -> dict[str, Any]:
    """List sitemaps submitted for a Search Console property.

    Args:
        site_url: Property URL (e.g., 'https://example.com/' or 'sc-domain:example.com').
        sitemap_index: Optional sitemap index URL to filter by.
    """
    service = get_search_console_service()
    kwargs: dict[str, Any] = {"siteUrl": site_url}
    if sitemap_index is not None:
        kwargs["sitemapIndex"] = sitemap_index
    try:
        response = service.sitemaps().list(**kwargs).execute()
    except HttpError as err:
        raise RuntimeError(_format_http_error(err)) from err
    sitemaps = response.get("sitemap", [])
    return {"sitemaps": sitemaps, "count": len(sitemaps)}


def get_sitemap(site_url: str, feedpath: str) -> dict[str, Any]:
    """Get status and details for a specific submitted sitemap.

    Args:
        site_url: Property URL.
        feedpath: Full URL of the sitemap (e.g., 'https://example.com/sitemap.xml').
    """
    service = get_search_console_service()
    try:
        return (
            service.sitemaps()
            .get(siteUrl=site_url, feedpath=feedpath)
            .execute()
        )
    except HttpError as err:
        raise RuntimeError(_format_http_error(err)) from err


def submit_sitemap(site_url: str, feedpath: str) -> dict[str, str]:
    """Submit a sitemap to Google Search Console (requires GSC_READONLY=false).

    Args:
        site_url: Property URL.
        feedpath: Full URL of the sitemap to submit.
    """
    service = get_search_console_service()
    try:
        service.sitemaps().submit(siteUrl=site_url, feedpath=feedpath).execute()
    except HttpError as err:
        raise RuntimeError(_format_http_error(err)) from err
    return {"status": "submitted", "site_url": site_url, "feedpath": feedpath}


def delete_sitemap(site_url: str, feedpath: str) -> dict[str, str]:
    """Delete a sitemap from Google Search Console (requires GSC_READONLY=false).

    Args:
        site_url: Property URL.
        feedpath: Full URL of the sitemap to delete.
    """
    service = get_search_console_service()
    try:
        service.sitemaps().delete(siteUrl=site_url, feedpath=feedpath).execute()
    except HttpError as err:
        raise RuntimeError(_format_http_error(err)) from err
    return {"status": "deleted", "site_url": site_url, "feedpath": feedpath}


def create_server() -> MCPServer:
    """Create the MCP server, exposing write tools only when GSC_READONLY=false."""
    server = MCPServer("google-search-console")
    for tool_fn in (
        list_sites,
        get_site,
        query_search_analytics,
        inspect_url,
        list_sitemaps,
        get_sitemap,
    ):
        server.tool()(tool_fn)

    if not is_readonly():
        server.tool()(submit_sitemap)
        server.tool()(delete_sitemap)

    return server


mcp = create_server()


def main() -> None:
    """Run the Google Search Console MCP server over stdio."""
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
