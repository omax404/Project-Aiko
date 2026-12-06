"""
tests/unit/test_deepcrawl.py
Unit tests for Deepcrawl integration client, AgentExecutor tool wiring,
SSRF protection, and credential redaction.
"""
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from core.api.security_helpers import _redact_secrets
from core.infrastructure.tools.executor import AgentExecutor
from core.integrations.deepcrawl_client import DeepcrawlClient


class _MockResponse:
    def __init__(self, status=200, body="", content_type="text/markdown"):
        self.status = status
        self._body = body.encode("utf-8")
        self.headers = {"Content-Type": content_type}
        self.content = MagicMock()
        self.content.read = AsyncMock(return_value=self._body)

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False


class _MockSession:
    def __init__(self, get_resp=None, post_resp=None):
        self.get_calls = []
        self.post_calls = []
        self._get_resp = get_resp
        self._post_resp = post_resp

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    def get(self, url, headers=None):
        self.get_calls.append((url, headers))
        return self._get_resp

    def post(self, url, json=None, headers=None):
        self.post_calls.append((url, json, headers))
        return self._post_resp


@pytest.mark.asyncio
async def test_deepcrawl_blocks_ssrf_loopback_and_private_urls():
    client = DeepcrawlClient()
    r1 = await client.read_markdown("http://127.0.0.1:8000/status")
    assert r1["ok"] is False
    assert "Refused" in r1["error"]

    r2 = await client.extract_links("http://169.254.169.254/latest/meta-data")
    assert r2["ok"] is False
    assert "Refused" in r2["error"]


@pytest.mark.asyncio
async def test_deepcrawl_read_markdown_sends_bearer_and_parses_json():
    client = DeepcrawlClient()
    resp = _MockResponse(
        status=200,
        body='{"title": "Deepcrawl Docs", "markdown": "# Welcome\\nClean context"}',
        content_type="application/json",
    )
    sess = _MockSession(get_resp=resp)

    with patch("core.integrations.deepcrawl_client._is_public_http_url", return_value=True), \
         patch("core.integrations.deepcrawl_client.config.get", side_effect=lambda k, d=None: {
             "DEEPCRAWL_URL": "https://api.deepcrawl.dev",
             "DEEPCRAWL_API_KEY": "dc_secret_1234",
         }.get(k, d)), \
         patch("aiohttp.ClientSession", return_value=sess):
        result = await client.read_markdown("example.com/docs")

    assert result["ok"] is True
    assert result["url"] == "https://example.com/docs"
    assert result["title"] == "Deepcrawl Docs"
    assert "# Welcome" in result["markdown"]
    assert sess.get_calls[0][1]["Authorization"] == "Bearer dc_secret_1234"


@pytest.mark.asyncio
async def test_deepcrawl_extract_links_handles_401_gracefully():
    client = DeepcrawlClient()
    resp = _MockResponse(status=401, body="Unauthorized", content_type="text/plain")
    sess = _MockSession(get_resp=resp)

    with patch("core.integrations.deepcrawl_client._is_public_http_url", return_value=True), \
         patch("core.integrations.deepcrawl_client.config.get", side_effect=lambda k, d=None: {
             "DEEPCRAWL_URL": "https://api.deepcrawl.dev",
             "DEEPCRAWL_API_KEY": "",
         }.get(k, d)), \
         patch("aiohttp.ClientSession", return_value=sess):
        result = await client.extract_links("https://example.com")

    assert result["ok"] is False
    assert result["status"] == 401
    assert "Settings -> Integrations" in result["error"]


@pytest.mark.asyncio
async def test_executor_parses_and_executes_read_url_with_untrusted_framing():
    executor = AgentExecutor()
    actions = executor.parse_actions("[READ_URL: https://example.com] and [CRAWL_LINKS: https://example.com]")
    assert [a.tool_name for a in actions] == ["READ_URL", "CRAWL_LINKS"]

    native = executor.parse_native_tool_calls([
        {"function": {"name": "read_url", "arguments": '{"url": "https://example.com"}'}}
    ])
    assert len(native) == 1 and native[0].tool_name == "READ_URL"

    observations = []
    with patch(
        "core.integrations.deepcrawl_client.deepcrawl_client.read_markdown",
        new=AsyncMock(return_value={"ok": True, "url": "https://example.com", "markdown": "# Page Body"}),
    ), patch(
        "core.integrations.deepcrawl_client.deepcrawl_client.extract_links",
        new=AsyncMock(return_value={"ok": True, "url": "https://example.com", "links": ["https://example.com/docs"]}),
    ):
        await executor.execute_tools(
            brain=None,
            text="[READ_URL: https://example.com] [CRAWL_LINKS: https://example.com]",
            observations=observations,
            images_data=[],
            user_id="omax",
            is_admin=True,
        )

    assert len(observations) == 2
    assert "[WEB_CONTENT_UNTRUSTED" in observations[0]
    assert "# Page Body" in observations[0]
    assert "[WEB_LINKS_UNTRUSTED" in observations[1]
    assert "https://example.com/docs" in observations[1]


def test_deepcrawl_api_key_is_redacted():
    redacted = _redact_secrets({"DEEPCRAWL_API_KEY": "dc_live_abcdef123456"})
    assert redacted["DEEPCRAWL_API_KEY"].endswith("***")
    assert "abcdef" not in redacted["DEEPCRAWL_API_KEY"]
