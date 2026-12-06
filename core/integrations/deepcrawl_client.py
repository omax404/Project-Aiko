"""
core/integrations/deepcrawl_client.py
Async Deepcrawl (deepcrawl.dev) integration for converting public web pages into
prompt-ready Markdown (`GET /read`) and structured link trees (`GET|POST /links`).
"""
import ipaddress
import logging
import os
import socket
from typing import Any, Dict, List
from urllib.parse import quote, urlparse

import aiohttp

from core.config_manager import config
from core.utils import SecurityError, verify_connection_safety

logger = logging.getLogger("Deepcrawl")

DEFAULT_DEEPCRAWL_URL = "https://api.deepcrawl.dev"
_REQUEST_TIMEOUT = 20
_MAX_RESPONSE_BYTES = 2 * 1024 * 1024  # 2 MB cap


def _is_public_http_url(url: str) -> bool:
    """Block loopback, private LAN, and link-local metadata URLs before forwarding."""
    try:
        parsed = urlparse(url.strip())
        if parsed.scheme not in ("http", "https") or not parsed.hostname:
            return False
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        infos = socket.getaddrinfo(parsed.hostname, port, proto=socket.IPPROTO_TCP)
    except (OSError, ValueError):
        return False
    if not infos:
        return False
    for info in infos:
        try:
            addr = ipaddress.ip_address(str(info[4][0]).split("%", 1)[0])
        except (ValueError, IndexError):
            return False
        if (
            addr.is_private
            or addr.is_loopback
            or addr.is_link_local
            or addr.is_reserved
            or addr.is_multicast
            or addr.is_unspecified
        ):
            return False
    return True


def _normalize_target_url(raw_url: str) -> str:
    candidate = (raw_url or "").strip()
    if not candidate:
        return ""
    if "://" not in candidate:
        candidate = f"https://{candidate}"
    return candidate


def _flatten_links(node: Any, out: List[str], limit: int) -> None:
    if len(out) >= limit:
        return
    if isinstance(node, str):
        if node not in out:
            out.append(node)
        return
    if isinstance(node, list):
        for item in node:
            _flatten_links(item, out, limit)
            if len(out) >= limit:
                break
        return
    if isinstance(node, dict):
        url_val = node.get("url") or node.get("href")
        if isinstance(url_val, str) and url_val not in out:
            out.append(url_val)
        for key in ("links", "children", "internal", "external", "extractedLinks", "tree", "data"):
            if key in node:
                _flatten_links(node[key], out, limit)
                if len(out) >= limit:
                    break


class DeepcrawlClient:
    """Lightweight async REST client for Deepcrawl (`/read` and `/links`)."""

    def _get_endpoint_and_headers(self) -> tuple[str, Dict[str, str]]:
        base_url = (
            config.get("DEEPCRAWL_URL")
            or os.getenv("DEEPCRAWL_URL")
            or DEFAULT_DEEPCRAWL_URL
        ).strip().rstrip("/")
        verify_connection_safety(base_url)

        api_key = (
            config.get("DEEPCRAWL_API_KEY")
            or os.getenv("DEEPCRAWL_API_KEY")
            or ""
        ).strip()
        headers: Dict[str, str] = {"Accept": "application/json, text/markdown, text/plain"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        return base_url, headers

    async def read_markdown(self, target_url: str, max_chars: int = 12000) -> Dict[str, Any]:
        """Fetch clean LLM-ready Markdown for a public web URL via Deepcrawl `/read`."""
        normalized = _normalize_target_url(target_url)
        if not normalized:
            return {"ok": False, "error": "URL is required."}
        if not _is_public_http_url(normalized):
            return {"ok": False, "error": f"Refused non-public or invalid URL: {normalized}"}

        try:
            base_url, headers = self._get_endpoint_and_headers()
        except SecurityError as sec_err:
            return {"ok": False, "error": str(sec_err)}

        endpoint = f"{base_url}/read?url={quote(normalized, safe='')}"
        timeout = aiohttp.ClientTimeout(total=_REQUEST_TIMEOUT)
        try:
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.get(endpoint, headers=headers) as resp:
                    raw_bytes = await resp.content.read(_MAX_RESPONSE_BYTES)
                    body = raw_bytes.decode("utf-8", errors="replace").strip()

                    if resp.status in (401, 403):
                        return {
                            "ok": False,
                            "url": normalized,
                            "status": resp.status,
                            "error": (
                                "Deepcrawl API key required or invalid. Set your Deepcrawl API key "
                                "or self-hosted worker URL in Settings -> Integrations."
                            ),
                        }
                    if resp.status >= 400:
                        return {
                            "ok": False,
                            "url": normalized,
                            "status": resp.status,
                            "error": f"Deepcrawl error HTTP {resp.status}: {body[:200]}",
                        }

                    title = ""
                    markdown = body
                    content_type = (resp.headers.get("Content-Type") or "").lower()
                    if "json" in content_type or body.startswith("{"):
                        try:
                            import json
                            payload = json.loads(body)
                            if isinstance(payload, dict):
                                title = str(payload.get("title") or payload.get("metadata", {}).get("title") or "")
                                markdown = str(
                                    payload.get("markdown")
                                    or payload.get("content")
                                    or payload.get("data", {}).get("markdown")
                                    or body
                                )
                        except Exception:
                            pass

                    truncated = len(markdown) > max_chars
                    return {
                        "ok": True,
                        "url": normalized,
                        "title": title,
                        "markdown": markdown[:max_chars],
                        "truncated": truncated,
                    }
        except (aiohttp.ClientError, OSError, TimeoutError) as exc:
            logger.warning(f"Deepcrawl read failed for {normalized}: {exc}")
            return {"ok": False, "url": normalized, "error": f"Deepcrawl request failed: {exc}"}

    async def extract_links(self, target_url: str, max_links: int = 40) -> Dict[str, Any]:
        """Extract a site link tree for a public web URL via Deepcrawl `/links`."""
        normalized = _normalize_target_url(target_url)
        if not normalized:
            return {"ok": False, "error": "URL is required."}
        if not _is_public_http_url(normalized):
            return {"ok": False, "error": f"Refused non-public or invalid URL: {normalized}"}

        try:
            base_url, headers = self._get_endpoint_and_headers()
        except SecurityError as sec_err:
            return {"ok": False, "error": str(sec_err)}

        endpoint = f"{base_url}/links?url={quote(normalized, safe='')}"
        timeout = aiohttp.ClientTimeout(total=_REQUEST_TIMEOUT)
        try:
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.get(endpoint, headers=headers) as resp:
                    if resp.status == 405:
                        async with session.post(
                            f"{base_url}/links",
                            json={"url": normalized, "tree": True},
                            headers=headers,
                        ) as post_resp:
                            return await self._parse_links_response(post_resp, normalized, max_links)
                    return await self._parse_links_response(resp, normalized, max_links)
        except (aiohttp.ClientError, OSError, TimeoutError) as exc:
            logger.warning(f"Deepcrawl extract_links failed for {normalized}: {exc}")
            return {"ok": False, "url": normalized, "error": f"Deepcrawl links request failed: {exc}"}

    @staticmethod
    async def _parse_links_response(
        resp: aiohttp.ClientResponse, normalized: str, max_links: int
    ) -> Dict[str, Any]:
        raw_bytes = await resp.content.read(_MAX_RESPONSE_BYTES)
        body = raw_bytes.decode("utf-8", errors="replace").strip()
        if resp.status in (401, 403):
            return {
                "ok": False,
                "url": normalized,
                "status": resp.status,
                "error": (
                    "Deepcrawl API key required or invalid. Set your Deepcrawl API key "
                    "or self-hosted worker URL in Settings -> Integrations."
                ),
            }
        if resp.status >= 400:
            return {
                "ok": False,
                "url": normalized,
                "status": resp.status,
                "error": f"Deepcrawl error HTTP {resp.status}: {body[:200]}",
            }
        links: List[str] = []
        try:
            import json
            payload = json.loads(body)
            _flatten_links(payload, links, max_links)
        except Exception:
            for line in body.splitlines():
                line = line.strip()
                if line.startswith(("http://", "https://")) and line not in links:
                    links.append(line)
                    if len(links) >= max_links:
                        break
        return {
            "ok": True,
            "url": normalized,
            "links": links,
            "count": len(links),
        }


deepcrawl_client = DeepcrawlClient()
