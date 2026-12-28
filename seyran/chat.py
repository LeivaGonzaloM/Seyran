"""Interactive terminal chat backed by local-first Ollama and local JSONL history."""

from __future__ import annotations

from pathlib import Path

from rich.console import Console
from rich.panel import Panel

from seyran.config import IdentityConfig, load_identity, load_runtime
from seyran.history import (
    DEFAULT_SESSION_ID,
    append_message,
    clear_session,
    list_sessions,
    load_messages,
)
from seyran.llm_client import chat_completion, check_ollama


def build_greeting(identity: IdentityConfig) -> str:
    """Create a neutral personalized greeting from the local identity config."""
    master = identity.master
    if master.preferred_name:
        label = (
            f"{master.form_of_address} {master.preferred_name}".strip()
            if master.form_of_address
            else master.preferred_name
        )
        return f"Hola, {label}. Soy {identity.agent_name} (modo local-first)."
    return f"Hola. Soy {identity.agent_name} (modo local-first)."


def send_single_turn(
    prompt_text: str,
    *,
    session_id: str = DEFAULT_SESSION_ID,
    home: Path | None = None,
) -> tuple[bool, str, str]:
    """Persist user prompt, call local Ollama, and persist reply when successful."""
    identity = load_identity(home)
    runtime = load_runtime(home)
    history = load_messages(session_id, limit=20, home=home)
    messages = [{"role": entry.role, "content": entry.content} for entry in history]
    messages.append({"role": "user", "content": prompt_text})

    append_message(session_id, "user", prompt_text, home=home)
    reply = chat_completion(messages, identity=identity, runtime=runtime)
    if reply.ok:
        append_message(session_id, "assistant", reply.content, model=reply.model, home=home)
        return True, reply.content, reply.model
    return False, reply.error or "Error desconocido al consultar el modelo local.", reply.model


def run_interactive_chat(
    *,
    session_id: str = DEFAULT_SESSION_ID,
    home: Path | None = None,
    console: Console | None = None,
) -> None:
    """Run the interactive terminal chat loop."""
    out = console or Console()
    identity = load_identity(home)
    runtime = load_runtime(home)
    ollama = check_ollama(runtime.ollama_host)

    ollama_info = (
        f"Ollama activo ({len(ollama.models)} modelos)"
        if ollama.reachable
        else f"Ollama sin conexión ({runtime.ollama_host})"
    )
    out.print(
        Panel(
            f"[bold]{build_greeting(identity)}[/bold]\n"
            f"Sesión: [cyan]{session_id}[/cyan] | {ollama_info}\n"
            "Comandos: /help, /status, /history, /sessions, /clear, /exit",
            title=identity.agent_name,
        )
    )

    while True:
        try:
            user_input = out.input("[bold cyan]Tú>[/bold cyan] ").strip()
        except (EOFError, KeyboardInterrupt):
            out.print("\n[dim]Sesión cerrada.[/dim]")
            break

        if not user_input:
            continue

        if user_input in {"/exit", "/quit"}:
            out.print("[dim]Hasta pronto.[/dim]")
            break
        if user_input == "/help":
            out.print(
                "Comandos disponibles:\n"
                "  /status   - Estado de identidad, perfil y Ollama\n"
                "  /history  - Últimos mensajes de esta sesión\n"
                "  /sessions - Sesiones locales guardadas\n"
                "  /clear    - Borra el historial de esta sesión\n"
                "  /exit     - Salir del chat"
            )
            continue
        if user_input == "/status":
            live_ollama = check_ollama(runtime.ollama_host)
            out.print(
                f"Agente: {identity.agent_name} | Idioma: {identity.language} | "
                f"Perfil: {runtime.hardware_profile} | Modelo: {runtime.model} | "
                f"ctx={runtime.context_length} | Ollama reachable={live_ollama.reachable}"
            )
            continue
        if user_input == "/sessions":
            sessions = list_sessions(home=home)
            out.print("Sesiones: " + (", ".join(sessions) if sessions else "(ninguna)"))
            continue
        if user_input == "/history":
            entries = load_messages(session_id, limit=20, home=home)
            if not entries:
                out.print("[dim]No hay mensajes en esta sesión.[/dim]")
                continue
            for entry in entries:
                prefix = "Tú" if entry.role == "user" else identity.agent_name
                out.print(
                    f"[dim]{entry.timestamp[:19]}[/dim] [bold]{prefix}:[/bold] {entry.content}"
                )
            continue
        if user_input == "/clear":
            removed = clear_session(session_id, home=home)
            out.print(
                "[yellow]Historial local eliminado.[/yellow]"
                if removed
                else "[dim]No había historial para eliminar.[/dim]"
            )
            continue

        ok, text, model = send_single_turn(user_input, session_id=session_id, home=home)
        if ok:
            out.print(
                f"[bold green]{identity.agent_name}[/bold green] [dim]({model})[/dim]: {text}"
            )
        else:
            out.print(f"[yellow]Sin respuesta local:[/yellow] {text}")
