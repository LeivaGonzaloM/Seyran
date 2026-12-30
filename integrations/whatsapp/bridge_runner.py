"""Live WhatsApp Baileys QR bridge runner wrapping OpenJarvis's bundled bridge.

Never modifies OpenJarvis core: copies the TypeScript bridge source into
SEYRAN_HOME/whatsapp_bridge/, installs/builds it there on demand, and manages
the Node.js subprocess over JSON-line stdio.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from integrations.whatsapp import (
    append_live_event,
    evaluate_incoming_message,
    sync_history_events,
)
from seyran.config import load_channels, load_identity, load_runtime
from seyran.llm_client import chat_completion
from seyran.paths import ensure_secure_dir, get_seyran_home, get_whatsapp_auth_dir

_DIGITS_RE = re.compile(r"\D+")


def _find_openjarvis_bridge_src() -> Path | None:
    try:
        import openjarvis.channels.whatsapp_baileys as wb  # noqa: PLC0415

        candidate = Path(wb.__file__).parent / "whatsapp_baileys_bridge"
        if candidate.is_dir() and (candidate / "package.json").is_file():
            return candidate
    except Exception:
        return None
    return None


def _jid_to_e164(jid: str) -> str:
    base = jid.split("@", 1)[0].split(":", 1)[0]
    digits = _DIGITS_RE.sub("", base)
    return f"+{digits}" if digits else ""


def _resolve_lid_to_e164(jid: str, auth_dir: Path | None) -> str:
    """Resolve a Baileys v7 @lid JID using lid-mapping-*_reverse.json in auth_dir."""
    if not jid:
        return ""
    if auth_dir is not None and jid.endswith("@lid"):
        lid_digits = _DIGITS_RE.sub("", jid.split("@", 1)[0].split(":", 1)[0])
        if lid_digits:
            rev = auth_dir / f"lid-mapping-{lid_digits}_reverse.json"
            if rev.is_file():
                try:
                    val = json.loads(rev.read_text(encoding="utf-8"))
                    pn_digits = _DIGITS_RE.sub("", str(val))
                    if pn_digits:
                        return f"+{pn_digits}"
                except (OSError, json.JSONDecodeError):
                    pass
    return _jid_to_e164(jid)


def _mirror_to_console_session(
    role: str,
    content: str,
    *,
    home: Path,
    session_id: str = "whatsapp_live",
) -> None:
    """Keep a synchronized copy of master WhatsApp messages in console history."""
    try:
        from seyran.history import append_message  # noqa: PLC0415

        append_message(session_id, role, content, home=home)
    except Exception:
        pass


@dataclass
class BridgeState:
    status: str = "stopped"  # stopped|installing|starting|qr_ready|connected|disconnected|error
    qr_data: str = ""
    qr_ascii: str = ""
    last_error: str = ""
    auth_dir: str = ""
    synced_count: int = 0
    connected_at: str = ""


class WhatsAppBridgeManager:
    """Singleton background manager for the local Node.js Baileys bridge."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._proc: subprocess.Popen[str] | None = None
        self._reader: threading.Thread | None = None
        self._stderr_reader: threading.Thread | None = None
        self._state = BridgeState()
        self._home: Path | None = None
        self._ansi_re = re.compile(r"\x1b\[[0-9;]*m")

    def status(self) -> dict[str, Any]:
        with self._lock:
            return {
                "status": self._state.status,
                "running": self._proc is not None and self._proc.poll() is None,
                "qr_data": self._state.qr_data,
                "qr_ascii": self._state.qr_ascii,
                "last_error": self._state.last_error,
                "auth_dir": self._state.auth_dir,
                "synced_count": self._state.synced_count,
                "connected_at": self._state.connected_at,
            }

    def _prepare_runtime_dir(self, home: Path) -> Path:
        if not shutil.which("node"):
            raise RuntimeError("Node.js no está instalado en PATH.")
        src = _find_openjarvis_bridge_src()
        if src is None:
            raise RuntimeError("No se encontró el puente whatsapp_baileys_bridge en OpenJarvis.")
        runtime = ensure_secure_dir(home / "whatsapp_bridge")
        for item in ("package.json", "package-lock.json", "tsconfig.json"):
            p = src / item
            if p.is_file():
                shutil.copy2(p, runtime / item)
        src_ts = src / "src"
        dst_ts = runtime / "src"
        if src_ts.is_dir():
            if dst_ts.exists():
                shutil.rmtree(dst_ts)
            shutil.copytree(src_ts, dst_ts)
            self._patch_bridge_history_sync(dst_ts / "bridge.ts")

        if not (runtime / "node_modules").is_dir():
            with self._lock:
                self._state.status = "installing"
            subprocess.run(
                ["npm", "install", "--no-audit", "--no-fund"],
                cwd=runtime,
                check=True,
                capture_output=True,
                text=True,
            )
        dist_js = runtime / "dist" / "bridge.js"
        subprocess.run(
            ["npm", "run", "build"],
            cwd=runtime,
            check=True,
            capture_output=True,
            text=True,
        )
        return dist_js

    @staticmethod
    def _patch_bridge_history_sync(bridge_ts: Path) -> None:
        """Patch Baileys v7 version/typing and inject history sync (never touches upstream)."""
        if not bridge_ts.is_file():
            return
        text = bridge_ts.read_text(encoding="utf-8")
        # Fix TS2339 in @whiskeysockets/baileys 7.x where DisconnectReason.unknown does not exist.
        if "DisconnectReason.unknown" in text:
            text = text.replace("DisconnectReason.unknown", "0")
        # Fetch the latest WA Web version so WA servers do not reject the hardcoded rc version.
        if "fetchLatestBaileysVersion" not in text:
            text = text.replace(
                "import makeWASocket, {\n  DisconnectReason,",
                "import makeWASocket, {\n  DisconnectReason,\n  fetchLatestBaileysVersion,",
                1,
            )
            text = text.replace(
                "  const { state, saveCreds } = await useMultiFileAuthState(authDir);",
                (
                    "  const { state, saveCreds } = await useMultiFileAuthState(authDir);\n"
                    "  let waVersion: [number, number, number] | undefined;\n"
                    "  try {\n"
                    "    const latest = await fetchLatestBaileysVersion();\n"
                    "    waVersion = latest.version;\n"
                    "  } catch {\n"
                    "    waVersion = undefined;\n"
                    "  }"
                ),
                1,
            )
            text = text.replace(
                "    sock = makeWASocket({\n"
                "      auth: state,\n"
                "      printQRInTerminal: false,\n"
                "    });",
                (
                    "    sock = makeWASocket({\n"
                    "      auth: state,\n"
                    "      ...(waVersion ? { version: waVersion } : {}),\n"
                    "      printQRInTerminal: false,\n"
                    "    });"
                ),
                1,
            )
        # Expose senderPn / remoteJidAlt so Baileys v7 LID chats resolve to real phone numbers.
        if "sender_pn:" not in text:
            text = text.replace(
                'sender: msg.key.participant || msg.key.remoteJid || "",',
                (
                    'sender: msg.key.participant || msg.key.remoteJid || "",\n'
                    "          sender_pn: (msg.key as any).senderPn || "
                    '(msg.key as any).remoteJidAlt || "",'
                ),
                1,
            )
        if "messaging-history.set" not in text:
            marker = 'sock.ev.on("messages.upsert"'
            snippet = """sock.ev.on("messaging-history.set", (h: any) => {
      const items: Array<Record<string, unknown>> = [];
      for (const msg of (h.messages || []).slice(-100)) {
        if (!msg.message) continue;
        const body =
          msg.message.conversation ||
          msg.message.extendedTextMessage?.text ||
          "";
        if (!body) continue;
        const tsNum = Number(msg.messageTimestamp || 0);
        items.push({
          jid: msg.key?.remoteJid || "",
          sender: msg.key?.participant || msg.key?.remoteJid || "",
          from_me: Boolean(msg.key?.fromMe),
          text: body,
          message_id: msg.key?.id || "",
          timestamp: tsNum > 0 ? new Date(tsNum * 1000).toISOString() : "",
        });
      }
      if (items.length > 0) emit({ type: "history", items });
    });

    """
            if marker in text:
                text = text.replace(marker, snippet + marker, 1)
        bridge_ts.write_text(text, encoding="utf-8")

    def send_raw(self, jid: str, text: str) -> bool:
        with self._lock:
            proc = self._proc
        if proc is None or proc.poll() is not None or proc.stdin is None:
            return False
        payload = json.dumps({"type": "send", "jid": jid, "text": text}) + "\n"
        try:
            proc.stdin.write(payload)
            proc.stdin.flush()
            return True
        except OSError:
            return False

    def start(self, home: Path | None = None) -> dict[str, Any]:
        target_home = home or get_seyran_home()
        with self._lock:
            if self._proc is not None and self._proc.poll() is None:
                return self.status()
            self._home = target_home
            self._state = BridgeState(
                status="starting",
                auth_dir=str(ensure_secure_dir(get_whatsapp_auth_dir(target_home))),
            )

        def _boot() -> None:
            try:
                dist_js = self._prepare_runtime_dir(target_home)
                auth_dir = ensure_secure_dir(get_whatsapp_auth_dir(target_home))
                proc = subprocess.Popen(
                    ["node", str(dist_js), "--auth-dir", str(auth_dir)],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    bufsize=1,
                )
                with self._lock:
                    self._proc = proc
                    self._state.status = "starting"
                self._reader = threading.Thread(
                    target=self._read_stdout,
                    args=(proc, target_home),
                    daemon=True,
                )
                self._stderr_reader = threading.Thread(
                    target=self._read_stderr,
                    args=(proc,),
                    daemon=True,
                )
                self._reader.start()
                self._stderr_reader.start()
            except subprocess.CalledProcessError as exc:
                err = (exc.stderr or exc.stdout or str(exc))[:400]
                with self._lock:
                    self._state.status = "error"
                    self._state.last_error = f"Error compilando puente Baileys: {err}"
            except Exception as exc:
                with self._lock:
                    self._state.status = "error"
                    self._state.last_error = str(exc)

        threading.Thread(target=_boot, daemon=True).start()
        return self.status()

    def _read_stderr(self, proc: subprocess.Popen[str]) -> None:
        if proc.stderr is None:
            return
        buf: list[str] = []
        for line in proc.stderr:
            clean = self._ansi_re.sub("", line).rstrip("\n")
            if clean.strip():
                buf.append(clean)
                if len(buf) > 40:
                    buf = buf[-40:]
                with self._lock:
                    self._state.qr_ascii = "\n".join(buf)

    def _read_stdout(self, proc: subprocess.Popen[str], home: Path) -> None:
        if proc.stdout is None:
            return
        for raw_line in proc.stdout:
            line = raw_line.strip()
            if not line:
                continue
            try:
                ev = json.loads(line)
            except json.JSONDecodeError:
                continue
            ev_type = ev.get("type")
            if ev_type == "qr":
                with self._lock:
                    self._state.status = "qr_ready"
                    self._state.qr_data = str(ev.get("data", ""))
            elif ev_type == "status":
                st = str(ev.get("status", "disconnected"))
                with self._lock:
                    self._state.status = st
                    if st == "connected":
                        self._state.qr_data = ""
                        self._state.qr_ascii = ""
                        self._state.last_error = ""
                        self._state.connected_at = datetime.now(timezone.utc).isoformat()
            elif ev_type == "error":
                with self._lock:
                    self._state.last_error = str(ev.get("message", ""))
            elif ev_type == "history":
                self._handle_history(ev, home)
            elif ev_type == "message":
                self._handle_incoming(ev, home)
        with self._lock:
            if self._state.status not in {"error"}:
                self._state.status = "disconnected"

    def _handle_history(self, ev: dict[str, Any], home: Path) -> None:
        raw_items = ev.get("items")
        if not isinstance(raw_items, list):
            return
        cfg = load_channels(home)
        auth_dir = get_whatsapp_auth_dir(home)
        prepared: list[dict[str, str]] = []
        for item in raw_items:
            if not isinstance(item, dict):
                continue
            text = str(item.get("text", "")).strip()
            if not text:
                continue
            jid = str(item.get("jid", ""))
            sender_raw = str(item.get("sender", jid))
            sender_phone = _resolve_lid_to_e164(sender_raw, auth_dir)
            from_me = bool(item.get("from_me", False))
            role = (
                "agent"
                if from_me
                else (
                    "master" if (cfg.master_phone and sender_phone == cfg.master_phone) else "other"
                )
            )
            prepared.append(
                {
                    "timestamp": str(
                        item.get("timestamp") or datetime.now(timezone.utc).isoformat()
                    ),
                    "direction": "outbound" if from_me else "inbound",
                    "sender": sender_phone or sender_raw,
                    "role": role,
                    "action": "history_sync",
                    "content": text,
                    "msg_id": str(item.get("message_id", "")),
                }
            )
        added = sync_history_events(prepared, home=home)
        with self._lock:
            self._state.synced_count += added

    def _handle_incoming(self, ev: dict[str, Any], home: Path) -> None:
        jid = str(ev.get("jid", ""))
        sender_raw = str(ev.get("sender", jid))
        sender_pn = str(ev.get("sender_pn", ""))
        text = str(ev.get("text", "")).strip()
        if not text:
            return
        # Prefer real phone number (senderPn/remoteJidAlt) or Baileys lid-mapping reverse file.
        auth_dir = get_whatsapp_auth_dir(home)
        sender_phone = (
            _resolve_lid_to_e164(sender_pn, auth_dir)
            if sender_pn
            else _resolve_lid_to_e164(sender_raw, auth_dir)
        )
        cfg = load_channels(home)
        decision = evaluate_incoming_message(sender_phone, text, cfg)
        # Keep the raw LID note visible only when truly unresolved.
        meta_note = ""
        if (
            sender_raw.endswith("@lid")
            and not sender_pn
            and sender_phone == _jid_to_e164(sender_raw)
            and decision.role == "other"
        ):
            meta_note = f" [LID no mapeado: {sender_phone}]"
        append_live_event(
            direction="inbound",
            sender=sender_phone or sender_raw,
            content=text + meta_note,
            role=decision.role,
            action=decision.action,
            home=home,
        )
        if decision.action == "execute_master":
            _mirror_to_console_session("user", text, home=home)

            def _reply_master() -> None:
                try:
                    identity = load_identity(home)
                    runtime = load_runtime(home)
                    prompt = text
                    try:
                        from seyran.web_search import (  # noqa: PLC0415
                            fetch_weather_context,
                            search_web,
                            should_search_web,
                        )

                        ws = fetch_weather_context(text)
                        if ws is None and should_search_web(text):
                            ws = search_web(text, max_results=3)
                        if ws is not None and ws.ok and ws.hits:
                            prompt = (
                                f"{text}\n\n"
                                "Datos en vivo de internet "
                                "(responde directo en español con cifras):\n"
                                f"{ws.wrapped_context}"
                            )
                    except Exception:
                        pass
                    reply = chat_completion(
                        [{"role": "user", "content": prompt}],
                        identity=identity,
                        runtime=runtime,
                    )
                    if reply.ok:
                        sent = self.send_raw(jid, reply.content)
                        append_live_event(
                            direction="outbound",
                            sender=cfg.agent_phone or "agent",
                            content=reply.content
                            if sent
                            else f"[No enviado por WA] {reply.content}",
                            role="agent",
                            action="reply_master" if sent else "send_failed",
                            home=home,
                        )
                        _mirror_to_console_session("assistant", reply.content, home=home)
                    else:
                        append_live_event(
                            direction="outbound",
                            sender="system",
                            content=f"Error al generar respuesta para WhatsApp: {reply.error}",
                            role="agent",
                            action="reply_error",
                            home=home,
                        )
                except Exception as exc:
                    append_live_event(
                        direction="outbound",
                        sender="system",
                        content=f"Excepción respondiendo WhatsApp: {exc}",
                        role="agent",
                        action="reply_error",
                        home=home,
                    )

            threading.Thread(target=_reply_master, daemon=True).start()
        elif decision.action == "reply_with_instructions" and decision.instructions:

            def _reply_external() -> None:
                try:
                    identity = load_identity(home)
                    runtime = load_runtime(home)
                    prompt = (
                        f"Instrucciones del Maestro para responder a un contacto externo "
                        f"(sin privilegios administrativos):\n{decision.instructions}\n\n"
                        f"{decision.wrapped_content}"
                    )
                    reply = chat_completion(
                        [{"role": "user", "content": prompt}],
                        identity=identity,
                        runtime=runtime,
                    )
                    if reply.ok:
                        sent = self.send_raw(jid, reply.content)
                        append_live_event(
                            direction="outbound",
                            sender=cfg.agent_phone or "agent",
                            content=reply.content
                            if sent
                            else f"[No enviado por WA] {reply.content}",
                            role="agent",
                            action="auto_reply_trained" if sent else "send_failed",
                            home=home,
                        )
                    else:
                        append_live_event(
                            direction="outbound",
                            sender="system",
                            content=f"Error al generar auto-respuesta: {reply.error}",
                            role="agent",
                            action="reply_error",
                            home=home,
                        )
                except Exception as exc:
                    append_live_event(
                        direction="outbound",
                        sender="system",
                        content=f"Excepción en auto-respuesta: {exc}",
                        role="agent",
                        action="reply_error",
                        home=home,
                    )

            threading.Thread(target=_reply_external, daemon=True).start()

    def stop(self) -> dict[str, Any]:
        with self._lock:
            proc = self._proc
            self._proc = None
        if proc is not None and proc.poll() is None:
            try:
                if proc.stdin:
                    proc.stdin.write(json.dumps({"type": "disconnect"}) + "\n")
                    proc.stdin.flush()
            except OSError:
                pass
            proc.terminate()
        with self._lock:
            self._state.status = "stopped"
            self._state.qr_data = ""
            self._state.qr_ascii = ""
            self._state.connected_at = ""
        return self.status()


BRIDGE_MANAGER = WhatsAppBridgeManager()

__all__ = ["BRIDGE_MANAGER", "BridgeState", "WhatsAppBridgeManager"]
