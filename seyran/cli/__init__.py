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
from seyran.voice import (
    detect_voice_capabilities,
    list_voices,
    synthesize_speech,
)
from seyran.web_console import run_console

console = Console()


@click.group(
    help="Seyran — Capa local-first desacoplada sobre OpenJarvis.",
    invoke_without_command=True,
)
@click.version_option(version=__version__, prog_name="seyran")
@click.pass_context
def cli(ctx: click.Context) -> None:
    """Top-level Seyran CLI group. Bare `seyran` launches the web console."""
    if ctx.invoked_subcommand is None:
        run_console(host="127.0.0.1", port=0, open_browser=True, home=get_seyran_home())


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


@cli.group("voice", help="Gestiona voz local (STT faster-whisper y TTS Kokoro/fallback).")
def voice_group() -> None:
    """Voice discovery, selection, and local synthesis testing."""


@voice_group.command("status", help="Muestra disponibilidad de STT/TTS local.")
def voice_status() -> None:
    identity = load_identity(get_seyran_home())
    caps = detect_voice_capabilities(identity.language)
    table = Table(title="Seyran Voice Status")
    table.add_column("Componente", style="cyan")
    table.add_column("Estado")
    table.add_row(
        "Backend configurado", f"{identity.voice_backend} (voice={identity.voice_id or 'auto'})"
    )
    table.add_row("Idioma / STT model", f"{identity.language} / {identity.stt_model}")
    table.add_row("Kokoro instalado", "Sí" if caps.kokoro_installed else "No")
    table.add_row("faster-whisper instalado", "Sí" if caps.faster_whisper_installed else "No")
    table.add_row("espeak-ng en PATH", "Sí" if caps.espeak_ng_installed else "No")
    table.add_row("ffmpeg en PATH", "Sí" if caps.ffmpeg_installed else "No")
    table.add_row("macOS say fallback", "Sí" if caps.macos_say_available else "No")
    table.add_row("OpenJarvis kokoro_tts", "OK" if caps.openjarvis_tts_loaded else "No disponible")
    table.add_row(
        "OpenJarvis faster_whisper", "OK" if caps.openjarvis_speech_loaded else "No disponible"
    )
    console.print(table)
    for note in caps.notes:
        console.print(f"[yellow]Nota:[/yellow] {note}")


@voice_group.command("list", help="Lista voces Kokoro y fallbacks locales disponibles.")
@click.option("--lang", "language", default=None, help="Filtra por idioma (ej. es, en, pt).")
@click.option("--no-fallbacks", is_flag=True, help="Mostrar solo voces Kokoro.")
def voice_list(language: str | None, no_fallbacks: bool) -> None:
    voices = list_voices(language=language, include_fallbacks=not no_fallbacks)
    if not voices:
        console.print("[yellow]No se encontraron voces para ese filtro.[/yellow]")
        return
    table = Table(title="Voces disponibles")
    table.add_column("ID", style="cyan")
    table.add_column("Backend")
    table.add_column("Idioma")
    table.add_column("Disponible")
    table.add_column("Descripción")
    for v in voices:
        table.add_row(
            v.voice_id,
            v.backend,
            v.language,
            "Sí" if v.available_now else "Requiere extra",
            v.description,
        )
    console.print(table)


@voice_group.command("set", help="Configura y persiste la voz local del agente.")
@click.argument("voice_id")
@click.option(
    "--backend",
    type=click.Choice(["kokoro", "macos-say", "espeak-ng"], case_sensitive=False),
    default=None,
    help="Backend TTS a usar.",
)
@click.option("--language", default=None, help="Idioma principal (ej. es, en).")
@click.option("--stt-model", default=None, help="Tamaño modelo faster-whisper (ej. base, small).")
def voice_set(
    voice_id: str,
    backend: str | None,
    language: str | None,
    stt_model: str | None,
) -> None:
    home = get_seyran_home()
    identity = load_identity(home)
    identity.voice_id = voice_id.strip()
    if backend is not None:
        identity.voice_backend = backend.lower()
    if language is not None:
        identity.language = language.strip()
    if stt_model is not None:
        identity.stt_model = stt_model.strip()
    path = save_identity(identity, home=home)
    console.print(
        f"[green]Voz actualizada:[/green] {identity.voice_backend} / {identity.voice_id} "
        f"(idioma={identity.language}, stt={identity.stt_model}) en {path}"
    )


@voice_group.command("test", help="Prueba la síntesis TTS local en el idioma configurado.")
@click.argument("text", required=False, default=None)
@click.option(
    "--out", "output_file", type=click.Path(dir_okay=False), default=None, help="Guardar audio."
)
@click.option("--no-fallback", is_flag=True, help="No usar fallback del sistema operativo.")
def voice_test(text: str | None, output_file: str | None, no_fallback: bool) -> None:
    from pathlib import Path  # noqa: PLC0415

    identity = load_identity(get_seyran_home())
    phrase = text or f"Hola, soy {identity.agent_name}. Prueba de voz local completada."
    out_path = Path(output_file).expanduser().resolve() if output_file else None
    result = synthesize_speech(
        phrase,
        identity=identity,
        output_path=out_path,
        allow_fallback=not no_fallback,
    )
    for warn in result.warnings:
        console.print(f"[yellow]Aviso:[/yellow] {warn}")
    if not result.ok:
        raise click.ClickException(result.error or "La prueba de voz falló.")
    console.print(
        f"[green]OK[/green] backend={result.backend_used} voz={result.voice_id} "
        f"bytes={result.audio_bytes_len} fallback={result.fallback_used}"
    )
    if result.output_path:
        console.print(f"Audio guardado en: {result.output_path}")


@cli.group("browser", help="Navegador vía MCP (agent-browser) con allowlist y anti-inyección.")
def browser_group() -> None:
    """Allowlisted browser automation commands backed by agent-browser MCP."""


@browser_group.command("status", help="Muestra estado de agent-browser y política de dominios.")
def browser_status() -> None:
    from integrations.browser import detect_agent_browser, load_browser_policy  # noqa: PLC0415

    ok, bin_path, version = detect_agent_browser()
    policy = load_browser_policy(get_seyran_home())
    table = Table(title="Seyran Browser (MCP)")
    table.add_column("Componente", style="cyan")
    table.add_column("Estado")
    table.add_row("agent-browser", f"{version} ({bin_path})" if ok else "No encontrado")
    table.add_row("Perfil MCP", policy.tools_profile)
    table.add_row("Redes privadas", "Permitidas" if policy.allow_private_networks else "Bloqueadas")
    table.add_row(
        "Allowlist dominios",
        ", ".join(policy.allowed_domains) if policy.allowed_domains else "(vacía — todo bloqueado)",
    )
    table.add_row("Acciones bloqueadas", ", ".join(policy.blocked_actions))
    console.print(table)


@browser_group.command("allow", help="Agrega un dominio a la allowlist del navegador.")
@click.argument("domain")
def browser_allow(domain: str) -> None:
    from integrations.browser.policy import (  # noqa: PLC0415
        load_browser_policy,
        normalize_domain,
        save_browser_policy,
    )

    norm = normalize_domain(domain)
    if not norm:
        raise click.ClickException("Dominio inválido.")
    home = get_seyran_home()
    policy = load_browser_policy(home)
    if norm not in policy.allowed_domains:
        policy.allowed_domains.append(norm)
    path = save_browser_policy(policy, home=home)
    console.print(f"[green]Dominio permitido:[/green] {norm} (política en {path})")


@browser_group.command("deny", help="Elimina un dominio de la allowlist del navegador.")
@click.argument("domain")
def browser_deny(domain: str) -> None:
    from integrations.browser.policy import (  # noqa: PLC0415
        load_browser_policy,
        normalize_domain,
        save_browser_policy,
    )

    norm = normalize_domain(domain)
    home = get_seyran_home()
    policy = load_browser_policy(home)
    policy.allowed_domains = [d for d in policy.allowed_domains if normalize_domain(d) != norm]
    path = save_browser_policy(policy, home=home)
    console.print(f"[yellow]Dominio removido:[/yellow] {norm} (política en {path})")


@browser_group.command("mcp-config", help="Imprime configuración JSON stdio para clientes MCP.")
def browser_mcp_config() -> None:
    import json  # noqa: PLC0415

    from integrations.browser import build_mcp_stdio_config, load_browser_policy  # noqa: PLC0415

    home = get_seyran_home()
    cfg = build_mcp_stdio_config(load_browser_policy(home), home=home)
    console.print(json.dumps(cfg, indent=2, ensure_ascii=False))


@browser_group.command("fetch", help="Obtiene una URL permitida como dato no confiable.")
@click.argument("url")
def browser_fetch(url: str) -> None:
    from integrations.browser import fetch_page_snapshot, load_browser_policy  # noqa: PLC0415

    home = get_seyran_home()
    res = fetch_page_snapshot(url, policy=load_browser_policy(home), home=home)
    if not res.ok:
        raise click.ClickException(res.error or "No se pudo leer la URL.")
    for warn in res.injection_warnings:
        console.print(f"[yellow]Alerta anti-inyección:[/yellow] {warn}")
    console.print(res.wrapped_content)


@browser_group.command("summarize", help="Resume una URL permitida usando el modelo local.")
@click.argument("url")
def browser_summarize(url: str) -> None:
    from integrations.browser import load_browser_policy, summarize_url  # noqa: PLC0415

    home = get_seyran_home()
    res = summarize_url(
        url,
        policy=load_browser_policy(home),
        identity=load_identity(home),
        runtime=load_runtime(home),
        home=home,
    )
    for warn in res.injection_warnings:
        console.print(f"[yellow]Alerta anti-inyección:[/yellow] {warn}")
    if not res.ok:
        raise click.ClickException(res.error or "No se pudo resumir la URL.")
    console.print(f"[dim]({res.model})[/dim] {res.summary}")


@cli.group("memory", help="Memoria local nativa y adaptador opcional OpenViking (HTTP).")
def memory_group() -> None:
    """Memory commands (works fully without OpenViking)."""


@memory_group.command("status", help="Muestra estado de memoria nativa y OpenViking opcional.")
def memory_status_cmd() -> None:
    from integrations.memory import get_memory_status  # noqa: PLC0415

    st = get_memory_status(get_seyran_home())
    table = Table(title="Seyran Memory")
    table.add_column("Componente", style="cyan")
    table.add_column("Estado")
    table.add_row("Backend activo", st.active_backend)
    table.add_row("OpenJarvis nativo", "OK" if st.openjarvis_native_ready else "No disponible")
    table.add_row("Entradas locales", str(st.native_count))
    table.add_row("OpenViking habilitado", "Sí" if st.openviking_enabled else "No (opcional)")
    table.add_row("OpenViking URL", st.openviking_url or "(no configurada)")
    table.add_row("OpenViking accesible", "Sí" if st.openviking_reachable else "No")
    table.add_row("Fallback nativo activo", "Sí" if st.fallback_active else "No")
    console.print(table)


@memory_group.command("remember", help="Guarda un hecho en la memoria activa.")
@click.argument("text")
@click.option("--tag", "tags", multiple=True, help="Etiqueta opcional (repetible).")
def memory_remember_cmd(text: str, tags: tuple[str, ...]) -> None:
    from integrations.memory import get_memory_store  # noqa: PLC0415

    store, used_fallback = get_memory_store(get_seyran_home())
    item = store.remember(text, tags=list(tags))
    if used_fallback:
        console.print("[yellow]OpenViking no disponible; usando fallback nativo.[/yellow]")
    console.print(f"[green]Guardado[/green] id={item.item_id} backend={item.source}")


@memory_group.command("recall", help="Busca en la memoria activa.")
@click.argument("query")
@click.option("--limit", default=10, type=int)
def memory_recall_cmd(query: str, limit: int) -> None:
    from integrations.memory import get_memory_store  # noqa: PLC0415

    store, used_fallback = get_memory_store(get_seyran_home())
    items = store.recall(query, limit=limit)
    if used_fallback:
        console.print("[yellow]OpenViking no disponible; usando fallback nativo.[/yellow]")
    if not items:
        console.print("[dim]Sin coincidencias.[/dim]")
        return
    for item in items:
        tag_str = f" [{', '.join(item.tags)}]" if item.tags else ""
        console.print(f"[cyan]{item.item_id}[/cyan]{tag_str}: {item.content}")


@memory_group.command("list", help="Lista entradas guardadas en memoria.")
@click.option("--limit", default=20, type=int)
def memory_list_cmd(limit: int) -> None:
    from integrations.memory import get_memory_store  # noqa: PLC0415

    store, _ = get_memory_store(get_seyran_home())
    items = store.list_items(limit=limit)
    if not items:
        console.print("[dim]Memoria vacía.[/dim]")
        return
    for item in items:
        tag_str = f" [{', '.join(item.tags)}]" if item.tags else ""
        console.print(f"[cyan]{item.item_id}[/cyan]{tag_str}: {item.content}")


@memory_group.command("forget", help="Elimina una entrada de memoria por ID.")
@click.argument("item_id")
def memory_forget_cmd(item_id: str) -> None:
    from integrations.memory import get_memory_store  # noqa: PLC0415

    store, _ = get_memory_store(get_seyran_home())
    ok = store.forget(item_id)
    if ok:
        console.print(f"[yellow]Eliminado[/yellow] id={item_id}")
    else:
        raise click.ClickException(f"No existe la entrada '{item_id}'.")


@cli.group("skills", help="Gestiona perfiles de skills, carga progresiva y skills.lock.")
def skills_group() -> None:
    """Skills management backed by skills/skills.lock."""


@skills_group.command("list", help="Lista entradas registradas en skills/skills.lock.")
def skills_list_cmd() -> None:
    from seyran.skills import load_lockfile, load_skills_state  # noqa: PLC0415

    state = load_skills_state(get_seyran_home())
    entries = load_lockfile()
    table = Table(title=f"Seyran Skills (activos: {', '.join(state.active_profiles) or 'ninguno'})")
    table.add_column("ID", style="cyan")
    table.add_column("Perfil")
    table.add_column("Licencia")
    table.add_column("Commit")
    table.add_column("Estado")
    for e in entries:
        active_flag = "activo" if e.profile in state.active_profiles else "inactivo"
        table.add_row(
            e.id, f"{e.profile} ({active_flag})", e.license, e.commit[:10], e.install_status
        )
    console.print(table)


@skills_group.command(
    "enable", help="Activa un perfil de skills (core, science, security, design)."
)
@click.argument("profile")
@click.option(
    "--confirm-authorized-defensive",
    is_flag=True,
    help="Confirma uso defensivo autorizado sobre objetivos propios (requerido para 'security').",
)
def skills_enable_cmd(profile: str, confirm_authorized_defensive: bool) -> None:
    from seyran.skills import enable_profile  # noqa: PLC0415

    try:
        state = enable_profile(
            profile,
            confirm_authorized_defensive=confirm_authorized_defensive,
            home=get_seyran_home(),
        )
    except (ValueError, PermissionError) as exc:
        raise click.ClickException(str(exc)) from exc
    console.print(f"[green]Perfiles activos:[/green] {', '.join(state.active_profiles)}")


@skills_group.command("disable", help="Desactiva un perfil de skills.")
@click.argument("profile")
def skills_disable_cmd(profile: str) -> None:
    from seyran.skills import disable_profile  # noqa: PLC0415

    state = disable_profile(profile, home=get_seyran_home())
    console.print(
        f"[yellow]Perfiles activos:[/yellow] {', '.join(state.active_profiles) or '(ninguno)'}"
    )


@skills_group.command(
    "index", help="Muestra el índice liviano progresivo dentro del tope de tokens."
)
def skills_index_cmd() -> None:
    from seyran.skills import build_progressive_index  # noqa: PLC0415

    idx, count = build_progressive_index(home=get_seyran_home())
    console.print(idx)
    console.print(f"[dim]Entradas incluidas: {count}[/dim]")


@skills_group.command("install", help="Instala una skill de skills.lock fuera del repositorio.")
@click.argument("skill_id")
@click.option(
    "--confirm-authorized-defensive",
    is_flag=True,
    help="Requerido para colecciones de perfil 'security'.",
)
def skills_install_cmd(skill_id: str, confirm_authorized_defensive: bool) -> None:
    from seyran.skills import install_skill_from_lock  # noqa: PLC0415

    try:
        dest = install_skill_from_lock(
            skill_id,
            home=get_seyran_home(),
            confirm_authorized_defensive=confirm_authorized_defensive,
        )
    except Exception as exc:
        raise click.ClickException(str(exc)) from exc
    console.print(f"[green]Skill instalada en:[/green] {dest}")


@cli.command("connect", help="Genera un borrador de conector bajo demanda con escaneo estático.")
@click.argument("target")
def connect_cmd(target: str) -> None:
    from seyran.connector_builder import build_connector_proposal  # noqa: PLC0415

    proposal = build_connector_proposal(target, home=get_seyran_home(), write_draft=True)
    console.print(f"[bold]Propuesta de conector:[/bold] {proposal.name}")
    console.print(f"  Rama sugerida: {proposal.branch_name}")
    console.print(f"  Borrador:      {proposal.adapter_path}")
    console.print(
        f"  Credencial:    variable de entorno {proposal.env_var} (nunca en chat ni repo)"
    )
    if proposal.scan_findings:
        console.print(f"[red]Hallazgos escaneo:[/red] {', '.join(proposal.scan_findings)}")
    else:
        console.print("[green]Escaneo estático limpio.[/green]")
    console.print(f"[yellow]Confirmación humana requerida.[/yellow] {proposal.notes}")


@cli.command("providers", help="Lista disponibilidad de conectores externos opcionales.")
def providers_cmd() -> None:
    from integrations.providers import detect_providers  # noqa: PLC0415

    table = Table(title="Conectores externos (bajo demanda)")
    table.add_column("Proveedor", style="cyan")
    table.add_column("Tipo")
    table.add_column("Disponible")
    table.add_column("Detalle")
    for p in detect_providers():
        table.add_row(p.name, p.kind, "Sí" if p.available else "No", p.detail)
    console.print(table)


@cli.group("whatsapp", help="Canal WhatsApp de doble número (master_phone / agent_phone).")
def whatsapp_group() -> None:
    """Dual-number WhatsApp commands wrapped around OpenJarvis channels."""


@whatsapp_group.command("status", help="Muestra configuración local del canal WhatsApp.")
def whatsapp_status_cmd() -> None:
    from integrations.whatsapp import list_outbound_queue  # noqa: PLC0415

    home = get_seyran_home()
    cfg = load_channels(home)
    queued = list_outbound_queue(home=home)
    table = Table(title="Seyran WhatsApp")
    table.add_column("Parámetro", style="cyan")
    table.add_column("Estado")
    table.add_row("Habilitado", "Sí" if cfg.enabled else "No (desactivado por defecto)")
    table.add_row("Adaptador", cfg.adapter)
    table.add_row("master_phone", "Configurado" if cfg.master_phone else "Sin definir")
    table.add_row("agent_phone", "Configurado" if cfg.agent_phone else "Sin definir")
    table.add_row("Allowlist estricta", "Sí" if cfg.strict_whitelist else "No")
    table.add_row("Admin en canal reporte", "Sí" if cfg.report_channel_admin else "No")
    table.add_row("Cola saliente pendiente", str(len(queued)))
    console.print(table)


@whatsapp_group.command("pair", help="Prepara el emparejamiento seguro por QR fuera del repo.")
@click.option("--accept-tos-risk", is_flag=True, help="Confirma aviso de riesgo de Baileys.")
def whatsapp_pair_cmd(accept_tos_risk: bool) -> None:
    from integrations.whatsapp import TOS_WARNING, prepare_pairing  # noqa: PLC0415

    home = get_seyran_home()
    cfg = load_channels(home)
    if cfg.adapter == "baileys" and not accept_tos_risk:
        console.print(f"[yellow]{TOS_WARNING}[/yellow]")
        raise click.ClickException(
            "Vuelve a ejecutar con --accept-tos-risk para confirmar el emparejamiento QR."
        )
    info = prepare_pairing(cfg, home=home)
    console.print(f"[green]Directorio de sesión preparado:[/green] {info['auth_dir']}")
    console.print(f"Adaptador: {info['adapter']}")
    console.print(f"OpenJarvis Baileys disponible: {info['openjarvis_baileys_available']}")


@cli.command("ingest", help="Ingiere una URL o archivo local como dato no confiable.")
@click.argument("source")
def ingest_cmd(source: str) -> None:
    from integrations.browser import load_browser_policy  # noqa: PLC0415
    from seyran.self_improver import ingest_resource  # noqa: PLC0415

    home = get_seyran_home()
    res = ingest_resource(source, browser_policy=load_browser_policy(home), home=home)
    if not res.ok:
        raise click.ClickException(res.error or "No se pudo ingerir el recurso.")
    for warn in res.injection_warnings:
        console.print(f"[yellow]Alerta anti-inyección:[/yellow] {warn}")
    console.print(f"[green]Ingerido como dato no confiable en:[/green] {res.artifact_path}")


@cli.command("rollback", help="Revierte una propuesta de auto-mejora por ID.")
@click.argument("proposal_id")
def rollback_cmd(proposal_id: str) -> None:
    from seyran.self_improver import rollback_proposal  # noqa: PLC0415

    try:
        ok = rollback_proposal(proposal_id, home=get_seyran_home())
    except ValueError as exc:
        raise click.ClickException(str(exc)) from exc
    if not ok:
        raise click.ClickException(f"Propuesta '{proposal_id}' no encontrada.")
    console.print(f"[yellow]Rollback completado para:[/yellow] {proposal_id}")


@cli.command("audit", help="Muestra eventos recientes de auditoría local.")
@click.option("--limit", default=20, type=int)
def audit_cmd(limit: int) -> None:
    from seyran.security import read_audit_events  # noqa: PLC0415

    events = read_audit_events(limit=limit, home=get_seyran_home())
    if not events:
        console.print("[dim]No hay eventos de auditoría registrados.[/dim]")
        return
    for ev in events:
        ts = str(ev.get("timestamp", ""))[:19]
        console.print(f"[dim]{ts}[/dim] {ev.get('event_type')}: {ev.get('detail')}")


@cli.command("export", help="Exporta y cifra el estado privado de Seyran fuera del repo.")
@click.argument("output_file", type=click.Path(dir_okay=False))
@click.option(
    "--password",
    prompt=True,
    hide_input=True,
    confirmation_prompt=True,
    help="Contraseña de cifrado (mínimo 8 caracteres).",
)
def export_cmd(output_file: str, password: str) -> None:
    from pathlib import Path  # noqa: PLC0415

    from seyran.backup import export_backup  # noqa: PLC0415

    try:
        out = export_backup(get_seyran_home(), Path(output_file).expanduser().resolve(), password)
    except (ValueError, FileNotFoundError) as exc:
        raise click.ClickException(str(exc)) from exc
    console.print(f"[green]Respaldo cifrado creado en:[/green] {out}")


@cli.command("import", help="Importa y descifra un respaldo creado con 'seyran export'.")
@click.argument("input_file", type=click.Path(exists=True, dir_okay=False))
@click.option("--password", prompt=True, hide_input=True, help="Contraseña del respaldo.")
def import_cmd(input_file: str, password: str) -> None:
    from pathlib import Path  # noqa: PLC0415

    from seyran.backup import import_backup  # noqa: PLC0415

    try:
        extracted = import_backup(
            Path(input_file).expanduser().resolve(),
            get_seyran_home(),
            password,
        )
    except (ValueError, FileNotFoundError) as exc:
        raise click.ClickException(str(exc)) from exc
    console.print(f"[green]Respaldo restaurado ({len(extracted)} elementos).[/green]")


@cli.command("update", help="Comprueba estado de actualización sin sobrescribir el núcleo.")
def update_cmd() -> None:
    import subprocess  # noqa: PLC0415

    from seyran.paths import get_repo_root  # noqa: PLC0415

    root = get_repo_root()
    proc = subprocess.run(
        ["git", "status", "--short", "--branch"],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    console.print(proc.stdout.strip() or "Repositorio limpio.")
    console.print(
        "[dim]Para actualizar de forma segura: git pull --ff-only && "
        "uv sync --python 3.12 --extra openjarvis --extra dev[/dim]"
    )


@cli.command("search", help="Busca información en internet en tiempo real (ddgs).")
@click.argument("query")
@click.option("--limit", default=5, type=int)
def search_cmd(query: str, limit: int) -> None:
    from seyran.web_search import search_web  # noqa: PLC0415

    res = search_web(query, max_results=limit)
    if not res.ok:
        raise click.ClickException(res.error or "No se pudo buscar en la web.")
    for idx, hit in enumerate(res.hits, start=1):
        console.print(f"[bold]{idx}. {hit.title}[/bold]\n   {hit.url}\n   [dim]{hit.snippet}[/dim]")


@cli.command("orchestrate", help="Ejecuta una tarea repartiendo áreas entre motores en orquesta.")
@click.argument("task")
@click.option(
    "--area",
    type=click.Choice(["auto", "code", "web", "build", "arch", "review", "gemini"]),
    default="auto",
)
@click.option("--no-web", is_flag=True, help="No consultar internet antes de delegar.")
def orchestrate_cmd(task: str, area: str, no_web: bool) -> None:
    from seyran.router.orchestrator import run_orchestrated_task  # noqa: PLC0415

    steps = run_orchestrated_task(task, area=area, include_web=not no_web, home=get_seyran_home())
    for step in steps:
        status = "[green]OK[/green]" if step.ok else "[yellow]ERROR[/yellow]"
        console.print(f"{status} [bold]{step.engine_id}[/bold] ({step.area})")
        if step.output:
            console.print(step.output)
        if step.error:
            console.print(f"[dim]{step.error}[/dim]")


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


@cli.command("web", help="Inicia y abre la consola web local en un puerto libre de 127.0.0.1.")
@click.option("--host", default="127.0.0.1", help="Dirección loopback (solo 127.0.0.1/localhost).")
@click.option("--port", default=0, type=int, help="Puerto (0 = detectar puerto libre).")
@click.option("--open/--no-open", "open_browser", default=True, help="Abrir URL en el navegador.")
def web_cmd(host: str, port: int, open_browser: bool) -> None:
    try:
        run_console(host=host, port=port, open_browser=open_browser, home=get_seyran_home())
    except ValueError as exc:
        raise click.ClickException(str(exc)) from exc


@cli.command("console", help="Alias de 'seyran web' (consola web local en puerto libre).")
@click.option("--host", default="127.0.0.1", help="Dirección loopback (solo 127.0.0.1/localhost).")
@click.option("--port", default=0, type=int, help="Puerto (0 = detectar puerto libre).")
@click.option("--open/--no-open", "open_browser", default=True, help="Abrir URL en el navegador.")
def console_cmd(host: str, port: int, open_browser: bool) -> None:
    try:
        run_console(host=host, port=port, open_browser=open_browser, home=get_seyran_home())
    except ValueError as exc:
        raise click.ClickException(str(exc)) from exc


def main() -> None:
    """Entry point registered as ``seyran`` console script."""
    cli()


__all__ = ["cli", "main"]
