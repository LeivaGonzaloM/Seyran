"""Local-first task router with cost/token caps and external-data warnings."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from seyran.config import ConnectorsConfig, load_connectors

LOCAL_PROVIDER = "ollama-local"
EXTERNAL_PROVIDERS = ("opencode", "openrouter", "claude", "gemini", "gemini-cli")


@dataclass
class SessionBudget:
    """Tracks token and USD spend caps for a single session."""

    max_tokens: int = 16000
    max_cost_usd: float = 0.50
    used_tokens: int = 0
    used_cost_usd: float = 0.0

    def can_spend(self, *, estimated_tokens: int = 0, estimated_cost_usd: float = 0.0) -> bool:
        return (
            self.used_tokens + estimated_tokens <= self.max_tokens
            and self.used_cost_usd + estimated_cost_usd <= self.max_cost_usd
        )

    def record(self, *, tokens: int = 0, cost_usd: float = 0.0) -> None:
        self.used_tokens += max(0, tokens)
        self.used_cost_usd += max(0.0, cost_usd)


@dataclass(frozen=True)
class RouteDecision:
    """Routing decision explaining provider choice and any required warnings."""

    provider: str
    is_external: bool
    allowed: bool
    reason: str
    warnings: list[str] = field(default_factory=list)


def _is_enabled(provider: str, cfg: ConnectorsConfig) -> bool:
    mapping = {
        "opencode": cfg.opencode_enabled,
        "openrouter": cfg.openrouter_enabled,
        "claude": cfg.claude_enabled,
        "gemini": cfg.gemini_enabled,
        "gemini-cli": cfg.gemini_cli_enabled,
    }
    return mapping.get(provider, False)


def route_task(
    task_kind: str = "chat",
    *,
    preferred_provider: str | None = None,
    budget: SessionBudget | None = None,
    estimated_tokens: int = 1000,
    estimated_cost_usd: float = 0.0,
    home: Path | None = None,
) -> RouteDecision:
    """Select local-first provider unless an external connector is explicitly enabled."""
    cfg = load_connectors(home)
    if not preferred_provider or preferred_provider == LOCAL_PROVIDER:
        return RouteDecision(
            provider=LOCAL_PROVIDER,
            is_external=False,
            allowed=True,
            reason=f"Enrutamiento local-first por defecto para '{task_kind}'.",
        )

    norm = preferred_provider.strip().lower()
    if not _is_enabled(norm, cfg):
        return RouteDecision(
            provider=LOCAL_PROVIDER,
            is_external=False,
            allowed=False,
            reason=(
                f"El conector externo '{norm}' está desactivado por defecto. "
                "Actívalo explícitamente antes de enviar datos fuera del equipo."
            ),
            warnings=[f"Fallback sugerido: mantener ejecución local ({LOCAL_PROVIDER})."],
        )

    if budget and not budget.can_spend(
        estimated_tokens=estimated_tokens,
        estimated_cost_usd=estimated_cost_usd,
    ):
        return RouteDecision(
            provider=LOCAL_PROVIDER,
            is_external=False,
            allowed=False,
            reason=(
                "Tope de tokens o costo de sesión alcanzado "
                f"(tokens={budget.used_tokens}/{budget.max_tokens}, "
                f"costo=${budget.used_cost_usd:.4f}/${budget.max_cost_usd:.2f})."
            ),
        )

    warnings: list[str] = []
    if cfg.external_data_warning:
        warnings.append(
            f"AVISO: Se enviarán datos externos al proveedor '{norm}'. "
            "No incluyas secretos, credenciales ni datos privados no autorizados."
        )

    return RouteDecision(
        provider=norm,
        is_external=True,
        allowed=True,
        reason=f"Conector externo '{norm}' habilitado bajo demanda para '{task_kind}'.",
        warnings=warnings,
    )


__all__ = [
    "EXTERNAL_PROVIDERS",
    "LOCAL_PROVIDER",
    "RouteDecision",
    "SessionBudget",
    "route_task",
]
