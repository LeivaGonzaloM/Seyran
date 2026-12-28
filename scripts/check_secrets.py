#!/usr/bin/env python3
"""Lightweight repository secret and privacy hygiene scanner.

Checks tracked or candidate files for common API keys, private keys,
committed .env files, WhatsApp auth artifacts, and obvious hardcoded secrets.
Exit code 0 if clean, 1 if findings are detected.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

FORBIDDEN_FILENAMES = {
    ".env",
    "credentials.json",
    "creds.json",
    "audit.jsonl",
}

FORBIDDEN_PATH_PARTS = {
    "whatsapp_auth",
    "baileys_auth",
    "auth_state",
    ".seyran",
}

SECRET_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("OpenAI / OpenRouter key", re.compile(r"\bsk-(?:or-v1-|proj-)?[A-Za-z0-9_-]{20,}\b")),
    ("Anthropic API key", re.compile(r"\bsk-ant-[A-Za-z0-9_-]{20,}\b")),
    ("Google API key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("GitHub token", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{30,}\b")),
    ("GitHub fine-grained token", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{30,}\b")),
    ("Private key block", re.compile(r"-----BEGIN (?:RSA |EC |DSA |OPENSSH )?PRIVATE KEY-----")),
    ("AWS Access Key ID", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("Slack token", re.compile(r"\bxox[baprs]-[0-9A-Za-z-]{10,}\b")),
    (
        "Hardcoded Bearer token",
        re.compile(
            r"Authorization[\"']?\s*[:=]\s*[\"']Bearer\s+[A-Za-z0-9._-]{25,}", re.IGNORECASE
        ),
    ),
]

SKIP_EXTENSIONS = {
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
    ".ico",
    ".pdf",
    ".zip",
    ".tar",
    ".gz",
    ".woff",
    ".woff2",
    ".ttf",
    ".otf",
    ".wav",
    ".mp3",
    ".m4a",
    ".onnx",
    ".gguf",
    ".safetensors",
    ".pt",
}


def list_files(root: Path, git_only: bool) -> list[Path]:
    if git_only and (root / ".git").exists():
        proc = subprocess.run(
            ["git", "ls-files", "--cached", "--others", "--exclude-standard"],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode == 0:
            return [root / line for line in proc.stdout.splitlines() if line.strip()]
    results: list[Path] = []
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        if any(
            part in {".git", ".venv", "venv", "node_modules", "__pycache__"} for part in path.parts
        ):
            continue
        results.append(path)
    return results


def scan_files(root: Path, git_only: bool = True) -> list[str]:
    findings: list[str] = []
    self_path = Path(__file__).resolve()
    for path in list_files(root, git_only=git_only):
        if not path.exists() or path.resolve() == self_path:
            continue
        rel = path.relative_to(root)
        if path.name in FORBIDDEN_FILENAMES:
            findings.append(f"[FORBIDDEN_FILE] {rel}")
            continue
        if any(part in FORBIDDEN_PATH_PARTS for part in rel.parts):
            findings.append(f"[FORBIDDEN_DIR] {rel}")
            continue
        if path.suffix.lower() in SKIP_EXTENSIONS:
            continue
        try:
            content = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for lineno, line in enumerate(content.splitlines(), start=1):
            if "check-secrets: ignore" in line:
                continue
            for label, pattern in SECRET_PATTERNS:
                if pattern.search(line):
                    findings.append(f"[SECRET:{label}] {rel}:{lineno}")
    return findings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Scan repository files for secrets and private artifacts."
    )
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="Repository root to scan.")
    parser.add_argument(
        "--all", action="store_true", help="Scan all files instead of only git-visible files."
    )
    args = parser.parse_args(argv)

    findings = scan_files(args.root.resolve(), git_only=not args.all)
    if findings:
        print("Secret scan FAILED:", file=sys.stderr)
        for item in findings:
            print(f"  - {item}", file=sys.stderr)
        return 1
    print("Secret scan PASSED: no secrets or forbidden artifacts found.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
