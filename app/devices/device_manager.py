from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path
from typing import Any


def _run_capture(command: list[str], timeout: int = 8) -> str:
    try:
        result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
        output = (result.stdout or "").strip()
        error = (result.stderr or "").strip()
        return "\n".join(part for part in (output, error) if part) or f"Polecenie zakończone kodem {result.returncode} bez komunikatu."
    except FileNotFoundError:
        return f"Nie znaleziono programu: {command[0]}"
    except subprocess.TimeoutExpired:
        return f"Przekroczono limit czasu ({timeout} s): {' '.join(command)}"
    except Exception as exc:
        return f"Błąd: {exc}"


def get_android_devices() -> list[dict[str, str]]:
    adb = shutil.which("adb")
    if not adb:
        return []
    output = _run_capture([adb, "devices", "-l"], timeout=10)
    devices: list[dict[str, str]] = []
    for line in output.splitlines():
        line = line.strip()
        if not line or line.startswith("List of devices") or "daemon" in line.lower() or "*" in line[:3]:
            continue
        parts = line.split()
        if len(parts) >= 2 and parts[1] in {"device", "unauthorized", "offline", "recovery", "sideload"}:
            devices.append({"serial": parts[0], "state": parts[1], "details": " ".join(parts[2:])})
    return devices


def get_serial_ports() -> list[dict[str, str]]:
    try:
        from serial.tools import list_ports
        return [
            {"device": port.device, "description": port.description or "Port szeregowy", "hwid": port.hwid or ""}
            for port in list_ports.comports()
        ]
    except Exception:
        return []


def get_ios_devices() -> list[str]:
    tool = shutil.which("idevice_id")
    if not tool:
        return []
    output = _run_capture([tool, "-l"], timeout=8)
    return [line.strip() for line in output.splitlines() if line.strip() and not line.lower().startswith(("error", "idevice"))]


def get_fastboot_devices() -> list[dict[str, str]]:
    tool = shutil.which("fastboot")
    if not tool:
        return []
    output = _run_capture([tool, "devices", "-l"], timeout=8)
    found: list[dict[str, str]] = []
    for line in output.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[1] == "fastboot":
            found.append({"serial": parts[0], "details": " ".join(parts[2:])})
    return found


def get_windows_usb_devices() -> list[str]:
    """Use built-in pnputil to enumerate present USB devices without extra Python packages."""
    if __import__("os").name != "nt":
        return []
    tool = shutil.which("pnputil")
    if not tool:
        return []
    output = _run_capture([tool, "/enum-devices", "/connected", "/class", "USB"], timeout=10)
    lines = [line.strip() for line in output.splitlines() if line.strip()]
    return lines[:180]


def get_windows_bluetooth_devices() -> list[str]:
    """Enumerate connected Bluetooth PnP devices on Windows using pnputil."""
    if __import__("os").name != "nt":
        return []
    tool = shutil.which("pnputil")
    if not tool:
        return []
    output = _run_capture([tool, "/enum-devices", "/connected", "/class", "Bluetooth"], timeout=10)
    return [line.strip() for line in output.splitlines() if line.strip()][:120]


def _read_optional_command(executable: str, args: list[str], timeout: int = 8) -> str:
    tool = shutil.which(executable)
    if not tool:
        return ""
    return _run_capture([tool, *args], timeout=timeout)


def get_tool_status() -> dict[str, str]:
    return {
        "adb": shutil.which("adb") or "",
        "fastboot": shutil.which("fastboot") or "",
        "idevice_id": shutil.which("idevice_id") or "",
        "ssh": shutil.which("ssh") or "",
        "arduino_cli": shutil.which("arduino-cli") or "",
        "esptool": shutil.which("esptool") or "",
        "docker": shutil.which("docker") or "",
        "wsl": shutil.which("wsl") or "",
        "pnputil": shutil.which("pnputil") or "",
        "kubectl": shutil.which("kubectl") or "",
    }


def get_device_inventory() -> dict[str, Any]:
    tools = get_tool_status()
    android = get_android_devices()
    serial = get_serial_ports()
    ios = get_ios_devices()
    fastboot = get_fastboot_devices()
    usb = get_windows_usb_devices()
    bluetooth = get_windows_bluetooth_devices()
    docker_info = _read_optional_command("docker", ["ps", "-a", "--format", "{{.Names}} · {{.Status}}"], timeout=8)
    wsl_info = _read_optional_command("wsl", ["-l", "-v"], timeout=8)
    kubectl_info = _read_optional_command("kubectl", ["get", "nodes", "-o", "wide"], timeout=8)
    lines = ["ANDROID / ADB"]
    if tools["adb"]:
        lines.append(f"ADB: {tools['adb']}")
        lines.extend(f"• {item['serial']} · {item['state']} · {item['details']}" for item in android)
        if not android:
            lines.append("Nie wykryto urządzeń ADB. Odblokuj telefon, włącz debugowanie USB i zaakceptuj klucz RSA komputera.")
    else:
        lines.append("Nie znaleziono adb.exe. Zainstaluj Android SDK Platform Tools i dodaj je do PATH.")
    lines.append("\nANDROID FASTBOOT / BOOTLOADER")
    lines.append(f"Fastboot: {tools['fastboot'] or 'nie znaleziono'}")
    lines.extend(f"• {item['serial']} · {item['details']}" for item in fastboot)
    if tools["fastboot"] and not fastboot:
        lines.append("Brak urządzeń w trybie bootloader.")
    lines.append("\nAPPLE iPHONE / iPAD")
    lines.append(f"libimobiledevice: {tools['idevice_id'] or 'nie znaleziono (opcjonalne)'}")
    lines.extend(f"• {serial_id}" for serial_id in ios)
    if tools["idevice_id"] and not ios:
        lines.append("Nie wykryto urządzeń Apple.")
    lines.append("\nPORTY SZEREGOWE / ARDUINO / ESP32")
    lines.append(f"Arduino CLI: {tools['arduino_cli'] or 'nie znaleziono'}")
    lines.append(f"esptool: {tools['esptool'] or 'nie znaleziono (opcjonalne)'}")
    lines.extend(f"• {p['device']} · {p['description']} · {p['hwid']}" for p in serial)
    if not serial:
        lines.append("Nie wykryto portów COM.")
    lines.append("\nWINDOWS USB / PLUG AND PLAY")
    lines.append(f"pnputil: {tools['pnputil'] or 'nie znaleziono'}")
    if usb:
        lines.extend("• " + line for line in usb[:80])
    else:
        lines.append("Brak danych USB lub lista jest niedostępna na tym systemie.")
    lines.append("\nBLUETOOTH / PNP")
    if bluetooth:
        lines.extend("• " + line for line in bluetooth[:60])
    else:
        lines.append("Brak wykrytych urządzeń Bluetooth lub lista niedostępna.")
    lines.append("\nRASPBERRY PI / INNE URZĄDZENIA SIECIOWE")
    lines.append(f"Klient SSH: {tools['ssh'] or 'nie znaleziono'}")
    lines.append("Połącz się przez konto użytkownika, klucz SSH lub ssh-agent; aplikacja nie zapisuje haseł.")
    lines.append("\nDOCKER / KONTENERY")
    lines.append(f"Docker CLI: {tools['docker'] or 'nie znaleziono'}")
    if docker_info:
        lines.extend(docker_info.splitlines()[:40])
    lines.append("\nWSL / LINUX")
    lines.append(f"WSL: {tools['wsl'] or 'nie znaleziono'}")
    if wsl_info:
        lines.extend(wsl_info.splitlines()[:40])
    lines.append("\nKUBERNETES / WĘZŁY")
    lines.append(f"kubectl: {tools['kubectl'] or 'nie znaleziono'}")
    if kubectl_info:
        lines.extend(kubectl_info.splitlines()[:40])
    return {"text": "\n".join(lines), "tools": tools, "android": android, "serial": serial,
            "ios": ios, "fastboot": fastboot, "usb": usb, "bluetooth": bluetooth,
            "docker": docker_info, "wsl": wsl_info, "kubectl": kubectl_info}


def adb_command(serial: str, *args: str) -> list[str]:
    adb = shutil.which("adb")
    if not adb:
        raise RuntimeError("Nie znaleziono adb.exe. Zainstaluj Android SDK Platform Tools.")
    if not serial or not re.fullmatch(r"[A-Za-z0-9._:-]{3,160}", serial):
        raise ValueError("Nieprawidłowy identyfikator urządzenia ADB.")
    return [adb, "-s", serial, *[str(arg) for arg in args]]


def ssh_command(host: str, user: str, port: int, remote_command: str) -> list[str]:
    ssh = shutil.which("ssh")
    if not ssh:
        raise RuntimeError("Nie znaleziono klienta OpenSSH (ssh.exe). Włącz Windows OpenSSH Client.")
    host = host.strip()
    user = user.strip()
    if not re.fullmatch(r"[A-Za-z0-9.-]{1,253}", host):
        raise ValueError("Nieprawidłowy host SSH.")
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,64}", user):
        raise ValueError("Nieprawidłowa nazwa użytkownika SSH.")
    if not 1 <= int(port) <= 65535:
        raise ValueError("Port SSH musi mieścić się w zakresie 1–65535.")
    if not remote_command.strip() or len(remote_command) > 2000:
        raise ValueError("Polecenie SSH jest puste lub zbyt długie.")
    return [ssh, "-p", str(int(port)), "-o", "ConnectTimeout=8", "-o", "BatchMode=yes", f"{user}@{host}", remote_command]


def arduino_compile_command(fqbn: str, sketch_dir: str | Path) -> list[str]:
    cli = shutil.which("arduino-cli")
    if not cli:
        raise RuntimeError("Nie znaleziono arduino-cli. Zainstaluj Arduino CLI i skonfiguruj core płytki.")
    if not re.fullmatch(r"[A-Za-z0-9_.:-]{3,180}", fqbn.strip()):
        raise ValueError("Podaj prawidłowy FQBN, np. arduino:avr:uno albo esp32:esp32:esp32.")
    path = Path(sketch_dir).expanduser().resolve()
    if not path.exists() or not path.is_dir():
        raise ValueError("Wskaż istniejący folder szkicu Arduino.")
    return [cli, "compile", "--fqbn", fqbn.strip(), str(path)]


def arduino_upload_command(fqbn: str, port: str, sketch_dir: str | Path, verify: bool = True) -> list[str]:
    cli = shutil.which("arduino-cli")
    if not cli:
        raise RuntimeError("Nie znaleziono arduino-cli.")
    if not re.fullmatch(r"[A-Za-z0-9_.:-]{3,180}", fqbn.strip()):
        raise ValueError("Podaj prawidłowy FQBN.")
    if not re.fullmatch(r"[A-Za-z0-9_.:/\\-]{2,160}", port.strip()):
        raise ValueError("Nieprawidłowy port urządzenia.")
    path = Path(sketch_dir).expanduser().resolve()
    if not path.exists() or not path.is_dir():
        raise ValueError("Wskaż istniejący folder szkicu Arduino.")
    command = [cli, "compile", "--upload", "--fqbn", fqbn.strip(), "--port", port.strip()]
    if verify:
        command.append("--verify")
    command.append(str(path))
    return command


def detect_devices() -> str:
    return str(get_device_inventory()["text"])


def device_inventory_ids(inventory: dict[str, Any]) -> set[str]:
    """Stable IDs used to announce newly connected mobile, serial, USB and Bluetooth devices."""
    found: set[str] = set()
    for item in inventory.get("android", []):
        serial = str(item.get("serial", "")).strip()
        if serial:
            found.add("android:" + serial)
    for item in inventory.get("serial", []):
        device = str(item.get("device", "")).strip()
        if device:
            found.add("serial:" + device)
    for item in inventory.get("ios", []):
        if str(item).strip():
            found.add("ios:" + str(item).strip())
    for item in inventory.get("fastboot", []):
        serial = str(item.get("serial", "")).strip()
        if serial:
            found.add("fastboot:" + serial)
    for category in ("usb", "bluetooth"):
        prefix = "usb:" if category == "usb" else "bluetooth:"
        for line in inventory.get(category, []):
            text = str(line).strip()
            if text.casefold().startswith("instance id:"):
                instance_id = text.split(":", 1)[1].strip()
                if instance_id:
                    found.add(prefix + instance_id)
    return found
