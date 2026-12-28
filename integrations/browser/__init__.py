"""agent-browser MCP integration with domain allowlist and prompt-injection guards."""

from integrations.browser.mcp_client import (
    BrowserFetchResult,
    BrowserSummaryResult,
    build_mcp_stdio_config,
    detect_agent_browser,
    fetch_page_snapshot,
    summarize_url,
)
from integrations.browser.policy import (
    BrowserPolicy,
    WrappedWebData,
    is_url_allowed,
    load_browser_policy,
    save_browser_policy,
    wrap_untrusted_web_content,
    write_trusted_agent_browser_config,
)

__all__ = [
    "BrowserFetchResult",
    "BrowserPolicy",
    "BrowserSummaryResult",
    "WrappedWebData",
    "build_mcp_stdio_config",
    "detect_agent_browser",
    "fetch_page_snapshot",
    "is_url_allowed",
    "load_browser_policy",
    "save_browser_policy",
    "summarize_url",
    "wrap_untrusted_web_content",
    "write_trusted_agent_browser_config",
]
