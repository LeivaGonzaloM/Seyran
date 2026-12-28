"""Command-line interface for Seyran (Click-based)."""

from __future__ import annotations

import shutil
import sys

import click
from rich.console import Console
from rich.table import Table

from seyran import __version__
from seyran.chat import run_interactive_chat, send_single_turn
from seyran.config import (
    is_initialized,
    load_channels,
    load_identity,
    load_runtime,
    render_system_prompt,
    save_identity,
)
from seyran.hardware import apply_tuning, detect_hardware, recommend_profile
from seyran.history import DEFAULT_SESSION_ID, load_messages
from seyran.onboarding import run_onboarding
from seyran.openjarvis_bridge import inspect_openjarvis
from seyran.paths import get_seyran_home
from seyran.web_console import run_console

console = Console()


@click.group(help="Seyran — Capa local-first desacoplada sobre OpenJarvis.")
@click.version_option(version=__version__, prog_name="seyran")
def cli() -> None:
    """Top-level Seyran CLI group."""


@cli.command("init", help="Ejecuta el onboarding local neutro (guarda fuera del repo).")
@click.option("--agent-name", default=None, help="Nombre del agente (por defecto: Seyran).")
@click.option("--language", default=None, help="Idioma principal (ej. es, en).")
@click.option("--voice-id", default="", help="Identificador de voz preferido (opcional).")
@click.option("--master-name", default=None, help="Nombre o alias preferido del Maestro.")
@click.option("--form-of-address", default=None, help="Tratamiento elegido (opcional).")
@click.option("--master-role", default=None, help="Rol o profesión del Maestro.")
@click.option("--master-projects", default=None, help="Proyectos separados por comas.")
@click.option("--master-preferences", default=None, help="Preferencias de estilo/trabajo.")
@click.option("--master-phone", default=None, help="Teléfono del Maestro en formato E.164.")
@click.option("--agent-phone", default=None, help="Teléfono asignado a Seyran en formato E.164.")
@click.option("--non-interactive", is_flag=True, help="No solicitar valores por stdin.")
def init_cmd(
    agent_name: str | None,
    language: str | None,
    voice_id: str,
    master_name: str | None,
    form_of_address: str | None,
    master_role: str | None,
    master_projects: str | None,
    master_preferences: str | None,
    master_phone: str | None,
    agent_phone: str | None,
    non_interactive: bool,
) -> None:
    home = get_seyran_home()
    if non_interactive:
        name = agent_name if agent_name is not None else "Seyran"
        lang = language if language is not None else "es"
        m_name = master_name or ""
        m_addr = form_of_address or ""
        m_role = master_role or ""
        m_projects_raw = master_projects or ""
        m_prefs = master_preferences or ""
        m_phone = master_phone or ""
        a_phone = agent_phone or ""
    else:
        console.print(f"[bold]Onboarding neutro de Seyran[/bold] (estado en: {home})")
        name = (
            agent_name
            if agent_name is not None
            else click.prompt("Nombre del agente", default="Seyran")
        )
        lang = language if language is not None else click.prompt("Idioma principal", default="es")
        m_name = (
            master_name
            if master_name is not None
            else click.prompt("Nombre o alias del Maestro (opcional)", default="")
        )
        m_addr = (
            form_of_address
            if form_of_address is not None
            else click.prompt("Tratamiento elegido (opcional)", default="")
        )
        m_role = (
            master_role
            if master_role is not None
            else click.prompt("Rol o profesión (opcional)", default="")
        )
        m_projects_raw = (
            master_projects
            if master_projects is not None
            else click.prompt("Proyectos activos separados por comas (opcional)", default="")
        )
        m_prefs = (
            master_preferences
            if master_preferences is not None
            else click.prompt("Preferencias de comunicación (opcional)", default="")
        )
        m_phone = (
            master_phone
            if master_phone is not None
            else click.prompt("master_phone en E.164 (opcional, ej. +549...)", default="")
        )
        a_phone = (
            agent_phone
            if agent_phone is not None
            else click.prompt("agent_phone en E.164 (opcional, número dedicado)", default="")
        )

    projects = [item.strip() for item in m_projects_raw.split(",") if item.strip()]
    try:
        identity_path, channels_path, runtime_path = run_onboarding(
            agent_name=name,
            language=lang,
            voice_id=voice_id,
            master_name=m_name,
            form_of_address=m_addr,
            master_role=m_role,
            master_projects=projects,
            master_preferences=m_prefs,
            master_phone=m_phone,
            agent_phone=a_phone,
            home=home,
        )
    except ValueError as exc:
        raise click.ClickException(str(exc)) from exc

    console.print("[green]Onboarding completado.[/green]")
    console.print(f"  Identidad: {identity_path}")
    console.print(f"  Canales:   {channels_path}")
    console.print(f"  Runtime:   {runtime_path}")


@cli.command("status", help="Muestra el estado actual de Seyran y su núcleo OpenJarvis.")
def status_cmd() -> None:
    home = get_seyran_home()
    initialized = is_initialized(home)
    identity = load_identity(home)
    runtime = load_runtime(home)
    oj = inspect_openjarvis()

    table = Table(title=f"{identity.agent_name} — Estado local")
    table.add_column("Componente", style="cyan")
    table.add_column("Estado")
    table.add_row("Home privado", str(home))
    table.add_row("Onboarding", "Completado" if initialized else "Pendiente (ejecuta: seyran init)")
    table.add_row("Agente / Idioma", f"{identity.agent_name} ({identity.language})")
    table.add_row(
        "Perfil hardware",
        f"{runtime.hardware_profile} | {runtime.model} | ctx={runtime.context_length}",
    )
    table.add_row(
        "OpenJarvis (fijado)",
        (
            f"Instalado {oj.version} (pin {oj.pinned_commit[:12]})"
            if oj.installed
            else f"No instalado (pin {oj.pinned_commit[:12]})"
        ),
    )
    console.print(table)


@cli.command("doctor", help="Diagnostica hardware, Python, OpenJarvis y binarios externos.")
def doctor_cmd() -> None:
    hw = detect_hardware(get_seyran_home())
    profile = recommend_profile(hw)
    oj = inspect_openjarvis()

    table = Table(title="Seyran Doctor")
    table.add_column("Chequeo", style="cyan")
    table.add_column("Resultado")
    py_ver = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
    py_ok = (3, 11) <= sys.version_info[:2] < (3, 14)
    table.add_row(
        "Python", f"{py_ver} ({'OK' if py_ok else 'FUERA DE RANGO OpenJarvis >=3.11,<3.14'})"
    )
    table.add_row(
        "SO / Arquitectura",
        f"{hw.os_name} {hw.os_release} ({hw.machine}){' [WSL2]' if hw.is_wsl else ''}",
    )
    table.add_row("CPU", f"{hw.cpu_brand} ({hw.cpu_cores_physical}C / {hw.cpu_cores_logical}T)")
    table.add_row(
        "RAM", f"{hw.ram_total_gb:.1f} GB total ({hw.ram_available_gb:.1f} GB disponible)"
    )
    table.add_row("GPU", f"{hw.gpu.vendor} — {hw.gpu.name} ({hw.gpu.vram_gb:.1f} GB)")
    table.add_row(
        "Disco libre", f"{hw.disk.free_gb:.1f} GB / {hw.disk.total_gb:.1f} GB ({hw.disk.path})"
    )
    table.add_row(
        "Perfil recomendado",
        f"{profile.profile_id} ({profile.ollama_model}, ctx={profile.context_length})",
    )
    table.add_row(
        "OpenJarvis",
        f"Instalado ({oj.version}, {len(oj.available_modules)} módulos)"
        if oj.installed
        else "No instalado",
    )

    for binary in (
        "uv",
        "ollama",
        "node",
        "agent-browser",
        "espeak-ng",
        "ffmpeg",
        "claude",
        "opencode",
        "gemini",
    ):
        found = shutil.which(binary)
        table.add_row(f"Binario: {binary}", found or "No encontrado")

    console.print(table)
    for warning in profile.warnings:
        console.print(f"[yellow]Aviso:[/yellow] {warning}")


@cli.command("tune", help="Calcula y opcionalmente aplica el perfil óptimo según hardware.")
@click.option("--dry-run", is_flag=True, help="Solo muestra los ajustes recomendados sin guardar.")
@click.option(
    "--apply", "apply_changes", is_flag=True, help="Aplica y guarda el perfil en runtime.toml."
)
@click.option(
    "--prefer-voice", is_flag=True, help="Reserva margen extra de RAM para STT/TTS local."
)
def tune_cmd(dry_run: bool, apply_changes: bool, prefer_voice: bool) -> None:
    if dry_run and apply_changes:
        raise click.ClickException("Usa --dry-run o --apply, no ambos a la vez.")

    hw = detect_hardware(get_seyran_home())
    profile = recommend_profile(hw, prefer_voice=prefer_voice)

    table = Table(title=f"Auto-optimización: {profile.profile_id}")
    table.add_column("Parámetro", style="cyan")
    table.add_column("Valor")
    table.add_row("Modelo Ollama", profile.ollama_model)
    table.add_row("Cuantización", profile.quantization)
    table.add_row("Ventana contexto", str(profile.context_length))
    table.add_row("Concurrencia máxima", str(profile.max_concurrency))
    table.add_row("Precarga voz", "Sí" if profile.enable_voice_preload else "No")
    table.add_row("Embeddings extra", "Sí" if profile.enable_extra_embeddings else "No")
    table.add_row("Visión simultánea", "Sí" if profile.enable_concurrent_vision else "No")
    table.add_row("Workers en segundo plano", "Sí" if profile.enable_background_workers else "No")
    table.add_row("Justificación", profile.rationale)
    console.print(table)

    for warning in profile.warnings:
        console.print(f"[yellow]Aviso:[/yellow] {warning}")

    if apply_changes:
        out_path = apply_tuning(profile, home=get_seyran_home())
        console.print(f"[green]Perfil aplicado en:[/green] {out_path}")
    else:
        console.print("[dim]Modo vista previa (--dry-run). Usa --apply para guardar.[/dim]")


@cli.group("config", help="Gestiona identidad y contexto local fuera del repositorio.")
def config_group() -> None:
    """Identity and configuration subcommands."""


@config_group.command("show", help="Muestra la configuración local (oculta teléfonos completos).")
def config_show() -> None:
    home = get_seyran_home()
    identity = load_identity(home)
    channels = load_channels(home)
    console.print(f"[bold]Home:[/bold] {home}")
    console.print(f"[bold]Agente:[/bold] {identity.agent_name} (idioma: {identity.language})")
    console.print(f"[bold]Maestro:[/bold] {identity.master.preferred_name or '(sin definir)'}")
    console.print(f"[bold]Rol:[/bold] {identity.master.role or '(sin definir)'}")
    projects_text = ", ".join(identity.master.projects) if identity.master.projects else "(ninguno)"
    console.print(f"[bold]Proyectos:[/bold] {projects_text}")
    console.print(f"[bold]WhatsApp habilitado:[/bold] {channels.enabled}")
    console.print(f"[bold]System prompt efectivo:[/bold]\n{render_system_prompt(identity)}")


@config_group.command("set-name", help="Actualiza el nombre del agente.")
@click.argument("name")
def config_set_name(name: str) -> None:
    cleaned = name.strip()
    if not cleaned:
        raise click.ClickException("El nombre no puede estar vacío.")
    home = get_seyran_home()
    identity = load_identity(home)
    identity.agent_name = cleaned
    path = save_identity(identity, home=home)
    console.print(f"[green]Nombre actualizado a '{cleaned}' en {path}.[/green]")


@config_group.command("set-master", help="Actualiza el contexto del Maestro.")
@click.option("--name", "preferred_name", default=None, help="Nombre o alias preferido.")
@click.option("--address", "form_of_address", default=None, help="Tratamiento elegido.")
@click.option("--role", default=None, help="Rol o profesión.")
@click.option("--projects", default=None, help="Proyectos separados por comas.")
@click.option("--preferences", default=None, help="Preferencias de respuesta/flujo.")
def config_set_master(
    preferred_name: str | None,
    form_of_address: str | None,
    role: str | None,
    projects: str | None,
    preferences: str | None,
) -> None:
    home = get_seyran_home()
    identity = load_identity(home)
    if preferred_name is not None:
        identity.master.preferred_name = preferred_name.strip()
    if form_of_address is not None:
        identity.master.form_of_address = form_of_address.strip()
    if role is not None:
        identity.master.role = role.strip()
    if projects is not None:
        identity.master.projects = [item.strip() for item in projects.split(",") if item.strip()]
    if preferences is not None:
        identity.master.preferences = preferences.strip()
    path = save_identity(identity, home=home)
    console.print(f"[green]Contexto del Maestro actualizado en {path}.[/green]")


@cli.command("chat", help="Inicia conversación directa en terminal con historial local.")
@click.option("--session", "session_id", default=DEFAULT_SESSION_ID, help="ID de sesión local.")
@click.option("--message", default=None, help="Envía un único mensaje (modo no interactivo).")
@click.option("--history", "show_history", is_flag=True, help="Muestra el historial de la sesión.")
def chat_cmd(session_id: str, message: str | None, show_history: bool) -> None:
    home = get_seyran_home()
    if show_history:
        try:
            entries = load_messages(session_id, limit=50, home=home)
        except ValueError as exc:
            raise click.ClickException(str(exc)) from exc
        if not entries:
            console.print("[dim]No hay mensajes guardados en esta sesión.[/dim]")
            return
        for entry in entries:
            console.print(f"[{entry.timestamp[:19]}] {entry.role}: {entry.content}")
        return

    if message is not None:
        try:
            ok, text, model = send_single_turn(message, session_id=session_id, home=home)
        except ValueError as exc:
            raise click.ClickException(str(exc)) from exc
        if ok:
            console.print(f"[dim]({model})[/dim] {text}")
            return
        raise click.ClickException(text)

    run_interactive_chat(session_id=session_id, home=home, console=console)


@cli.command("web", help="Inicia la consola web local en un puerto libre de 127.0.0.1.")
@click.option("--host", default="127.0.0.1", help="Dirección loopback (solo 127.0.0.1/localhost).")
@click.option("--port", default=0, type=int, help="Puerto (0 = detectar puerto libre).")
@click.option("--open", "open_browser", is_flag=True, help="Abrir URL en el navegador.")
def web_cmd(host: str, port: int, open_browser: bool) -> None:
    try:
        run_console(host=host, port=port, open_browser=open_browser, home=get_seyran_home())
    except ValueError as exc:
        raise click.ClickException(str(exc)) from exc


@cli.command("console", help="Alias de 'seyran web' (consola web local en puerto libre).")
@click.option("--host", default="127.0.0.1", help="Dirección loopback (solo 127.0.0.1/localhost).")
@click.option("--port", default=0, type=int, help="Puerto (0 = detectar puerto libre).")
@click.option("--open", "open_browser", is_flag=True, help="Abrir URL en el navegador.")
def console_cmd(host: str, port: int, open_browser: bool) -> None:
    try:
        run_console(host=host, port=port, open_browser=open_browser, home=get_seyran_home())
    except ValueError as exc:
        raise click.ClickException(str(exc)) from exc


def main() -> None:
    """Entry point registered as ``seyran`` console script."""
    cli()


__all__ = ["cli", "main"]
