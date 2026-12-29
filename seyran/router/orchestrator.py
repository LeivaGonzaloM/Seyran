"""Multi-engine orchestrator assigning specialized areas to free/local/configured engines."""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path

from integrations.opencode import run_opencode_prompt
from integrations.openrouter import chat_openrouter
from integrations.providers import run_claude_cli, run_gemini_cli
from seyran.config import load_identity, load_runtime
from seyran.llm_client import chat_completion, check_ollama
from seyran.web_search import search_web

OPENROUTER_FREE_MODELS = [
    "meta-llama/llama-3.3-70b-instruct:free",
    "deepseek/deepseek-r1:free",
    "google/gemma-3-27b-it:free",
]


@dataclass(frozen=True)
class EngineAssignment:
    """Specialized role assigned to an engine in Seyran's orchestra."""

    engine_id: str
    area: str
    tier: str  # "local-free" | "cloud-free" | "cli-local" | "api"
    available: bool
    detail: str
    free_models: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class OrchestrationStepResult:
    engine_id: str
    area: str
    ok: bool
    output: str
    error: str | None = None


def get_orchestra_team(home: Path | None = None) -> list[EngineAssignment]:
    """Detect all real engines and assign each a specialized project area."""
    runtime = load_runtime(home)
    ollama = check_ollama(runtime.ollama_host)
    opencode_bin = shutil.which("opencode")
    claude_bin = shutil.which("claude")
    gemini_bin = shutil.which("gemini")
    browser_bin = shutil.which("agent-browser")
    or_key = bool(os.environ.get("OPENROUTER_API_KEY", "").strip())
    gem_key = bool(
        os.environ.get("GEMINI_API_KEY", "").strip() or os.environ.get("GOOGLE_API_KEY", "").strip()
    )
    ant_key = bool(os.environ.get("ANTHROPIC_API_KEY", "").strip())

    ddgs_ok = True
    try:
        import ddgs  # noqa: F401, PLC0415
    except Exception:
        ddgs_ok = False

    return [
        EngineAssignment(
            engine_id="web-search",
            area="Internet en tiempo real & investigación",
            tier="cloud-free",
            available=ddgs_ok,
            detail="ddgs listo (sin API key)" if ddgs_ok else "ddgs no instalado",
        ),
        EngineAssignment(
            engine_id="ollama-local",
            area="Coordinación, privacidad & chat principal",
            tier="local-free",
            available=ollama.reachable and bool(ollama.models),
            detail=(
                f"{len(ollama.models)} modelos locales activos"
                if ollama.reachable and ollama.models
                else (
                    "Ollama activo sin modelos descargados"
                    if ollama.reachable
                    else "Ollama offline (ejecuta: ollama serve)"
                )
            ),
            free_models=ollama.models[:5],
        ),
        EngineAssignment(
            engine_id="opencode",
            area="Construcción de código, proyectos web & sistemas",
            tier="cli-local",
            available=bool(opencode_bin),
            detail=opencode_bin or "No instalado",
        ),
        EngineAssignment(
            engine_id="claude-cli",
            area="Arquitectura, revisión de código & refactor",
            tier="cli-local",
            available=bool(claude_bin),
            detail=claude_bin or "No instalado",
        ),
        EngineAssignment(
            engine_id="openrouter-free",
            area="Razonamiento avanzado (modelos :free)",
            tier="cloud-free",
            available=or_key,
            detail=(
                "OPENROUTER_API_KEY configurada"
                if or_key
                else "Requiere OPENROUTER_API_KEY (cuenta gratuita en openrouter.ai)"
            ),
            free_models=OPENROUTER_FREE_MODELS,
        ),
        EngineAssignment(
            engine_id="gemini-cli",
            area="Síntesis rápida & tareas auxiliares en terminal",
            tier="cli-local",
            available=bool(gemini_bin),
            detail=gemini_bin or "No instalado (opcional)",
        ),
        EngineAssignment(
            engine_id="gemini-api",
            area="Multimodal & contexto largo",
            tier="api",
            available=gem_key,
            detail=(
                "GEMINI_API_KEY configurada"
                if gem_key
                else "Requiere GEMINI_API_KEY (tier gratis en AI Studio)"
            ),
        ),
        EngineAssignment(
            engine_id="claude-api",
            area="Análisis profundo alternativo (API)",
            tier="api",
            available=ant_key,
            detail="ANTHROPIC_API_KEY configurada" if ant_key else "Requiere ANTHROPIC_API_KEY",
        ),
        EngineAssignment(
            engine_id="browser-mcp",
            area="Navegación & automatización web (MCP)",
            tier="local-free",
            available=bool(browser_bin),
            detail=browser_bin or "No instalado",
        ),
    ]


def run_orchestrated_task(
    task: str,
    *,
    area: str = "auto",
    include_web: bool = True,
    home: Path | None = None,
) -> list[OrchestrationStepResult]:
    """Run a task across Seyran's specialized engines according to availability."""
    results: list[OrchestrationStepResult] = []
    web_context = ""
    if include_web:
        ws = search_web(task, max_results=4)
        if ws.ok and ws.hits:
            web_context = ws.wrapped_context
            summary = "\n".join(f"- {h.title} ({h.url})" for h in ws.hits)
            results.append(
                OrchestrationStepResult(
                    engine_id="web-search",
                    area="Internet en tiempo real",
                    ok=True,
                    output=summary,
                )
            )
        else:
            results.append(
                OrchestrationStepResult(
                    engine_id="web-search",
                    area="Internet en tiempo real",
                    ok=False,
                    output="",
                    error=ws.error or "Sin resultados",
                )
            )

    prompt = f"{task}\n\nContexto web reciente:\n{web_context}" if web_context else task
    team = {e.engine_id: e for e in get_orchestra_team(home)}
    norm_area = area.strip().lower()

    if norm_area in {"code", "web", "build"} and team["opencode"].available:
        ok, out = run_opencode_prompt(prompt, timeout=90.0)
        results.append(
            OrchestrationStepResult(
                engine_id="opencode",
                area=team["opencode"].area,
                ok=ok,
                output=out if ok else "",
                error=None if ok else out,
            )
        )
        return results

    if norm_area in {"arch", "review"} and team["claude-cli"].available:
        ok, out = run_claude_cli(prompt, timeout=90.0)
        results.append(
            OrchestrationStepResult(
                engine_id="claude-cli",
                area=team["claude-cli"].area,
                ok=ok,
                output=out if ok else "",
                error=None if ok else out,
            )
        )
        return results

    if norm_area == "gemini" and team["gemini-cli"].available:
        ok, out = run_gemini_cli(prompt, timeout=90.0)
        results.append(
            OrchestrationStepResult(
                engine_id="gemini-cli",
                area=team["gemini-cli"].area,
                ok=ok,
                output=out if ok else "",
                error=None if ok else out,
            )
        )
        return results

    # Default auto strategy: local Ollama -> OpenRouter free -> Claude CLI -> OpenCode CLI
    if team["ollama-local"].available:
        identity = load_identity(home)
        runtime = load_runtime(home)
        reply = chat_completion(
            [{"role": "user", "content": prompt}],
            identity=identity,
            runtime=runtime,
        )
        results.append(
            OrchestrationStepResult(
                engine_id="ollama-local",
                area=team["ollama-local"].area,
                ok=reply.ok,
                output=reply.content,
                error=reply.error,
            )
        )
        if reply.ok:
            return results

    if team["openrouter-free"].available:
        reply = chat_openrouter(
            [{"role": "user", "content": prompt}],
            model=OPENROUTER_FREE_MODELS[0],
        )
        results.append(
            OrchestrationStepResult(
                engine_id="openrouter-free",
                area=team["openrouter-free"].area,
                ok=reply.ok,
                output=reply.content,
                error=reply.error,
            )
        )
        if reply.ok:
            return results

    if not results or all(not r.ok for r in results if r.engine_id != "web-search"):
        results.append(
            OrchestrationStepResult(
                engine_id="orchestrator",
                area="Coordinación",
                ok=False,
                output="",
                error=(
                    "No hay ningún motor LLM listo para responder todavía. "
                    "Opciones gratuitas: (1) inicia `ollama serve` y descarga un modelo, "
                    "(2) define `OPENROUTER_API_KEY` gratuita en tu entorno, o "
                    "(3) elige área 'code' (OpenCode) o 'arch' (Claude CLI)."
                ),
            )
        )
    return results


__all__ = [
    "EngineAssignment",
    "OPENROUTER_FREE_MODELS",
    "OrchestrationStepResult",
    "get_orchestra_team",
    "run_orchestrated_task",
]
