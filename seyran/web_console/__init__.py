"""Local-only web console served on a free 127.0.0.1 port."""

from seyran.web_console.server import create_app, find_free_port, run_console

__all__ = ["create_app", "find_free_port", "run_console"]
