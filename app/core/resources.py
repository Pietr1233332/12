from __future__ import annotations

import gc
import subprocess
from dataclasses import dataclass

import psutil
import requests


@dataclass
class ResourceSnapshot:
    ram_used_gb: float
    ram_total_gb: float
    ram_percent: float
    cpu_percent: float = 0.0
    gpu_used_gb: float | None = None
    gpu_total_gb: float | None = None
    gpu_percent: float | None = None


def get_snapshot() -> ResourceSnapshot:
    mem = psutil.virtual_memory()
    snap = ResourceSnapshot(mem.used / (1024 ** 3), mem.total / (1024 ** 3), mem.percent, psutil.cpu_percent(interval=None))
    try:
        raw = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=memory.used,memory.total", "--format=csv,noheader,nounits"],
            text=True, stderr=subprocess.DEVNULL, timeout=2,
        ).strip().splitlines()[0]
        used, total = [float(x.strip()) / 1024 for x in raw.split(",")[:2]]
        snap.gpu_used_gb, snap.gpu_total_gb = used, total
        snap.gpu_percent = (used / total * 100) if total else None
    except Exception:
        pass
    return snap


def unload_ollama_models(base_url: str = "http://127.0.0.1:11434") -> tuple[int, list[str]]:
    """Ask Ollama to unload every currently loaded model; does not kill Ollama."""
    unloaded: list[str] = []
    try:
        response = requests.get(f"{base_url.rstrip('/')}/api/ps", timeout=3)
        response.raise_for_status()
        models = response.json().get("models", [])
        for item in models:
            name = item.get("name") or item.get("model")
            if not name:
                continue
            try:
                requests.post(
                    f"{base_url.rstrip('/')}/api/generate",
                    json={"model": name, "prompt": "", "stream": False, "keep_alive": 0},
                    timeout=30,
                ).raise_for_status()
                unloaded.append(name)
            except requests.RequestException:
                continue
    except requests.RequestException:
        pass
    gc.collect()
    return len(unloaded), unloaded
