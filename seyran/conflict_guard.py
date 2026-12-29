"""Local process & port conflict detector for Seyran and WhatsApp bridges."""

from __future__ import annotations

import os
from dataclasses import dataclass

import psutil


@dataclass(frozen=True)
class ProcessConflict:
    pid: int
    kind: str  # "seyran" | "whatsapp_bridge" | "port"
    detail: str
    ports: list[int]


def detect_conflicts(*, extra_ports: tuple[int, ...] = (5050, 5051)) -> list[ProcessConflict]:
    """Detect other running Seyran instances, WhatsApp bridges, or conflicting ports."""
    my_pid = os.getpid()
    conflicts: list[ProcessConflict] = []
    seen_pids: set[int] = set()

    for proc in psutil.process_iter(["pid", "name", "cmdline"]):
        try:
            pid = int(proc.info["pid"])
            if pid == my_pid:
                continue
            cmdline = " ".join(proc.info.get("cmdline") or [])
            low = cmdline.lower()
            is_other_seyran = "seyran.py" in low or (
                "seyran" in low
                and "python" in (proc.info.get("name") or "").lower()
                and "seyranai" not in low
            )
            is_other_bridge = "whatsapp_bridge/index.js" in low or (
                "whatsapp_bridge" in low and "bridge.js" in low and "seyranai" not in low
            )
            if not (is_other_seyran or is_other_bridge):
                continue
            ports: list[int] = []
            try:
                for conn in proc.net_connections(kind="tcp"):
                    if conn.status == psutil.CONN_LISTEN and conn.laddr:
                        ports.append(int(conn.laddr.port))
            except (psutil.AccessDenied, psutil.NoSuchProcess, OSError):
                pass
            kind = "whatsapp_bridge" if is_other_bridge else "seyran"
            conflicts.append(
                ProcessConflict(
                    pid=pid,
                    kind=kind,
                    detail=cmdline[:140],
                    ports=sorted(set(ports)),
                )
            )
            seen_pids.add(pid)
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            continue

    # Also check legacy Seyran ports if occupied by any unknown process
    try:
        for conn in psutil.net_connections(kind="tcp"):
            if conn.status != psutil.CONN_LISTEN or not conn.laddr:
                continue
            port = int(conn.laddr.port)
            pid = int(conn.pid or 0)
            if port in extra_ports and pid and pid != my_pid and pid not in seen_pids:
                conflicts.append(
                    ProcessConflict(
                        pid=pid,
                        kind="port",
                        detail=f"Puerto {port} ocupado por otro proceso (PID {pid})",
                        ports=[port],
                    )
                )
                seen_pids.add(pid)
    except (psutil.AccessDenied, OSError):
        pass

    return conflicts


__all__ = ["ProcessConflict", "detect_conflicts"]
