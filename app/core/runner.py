from __future__ import annotations

import os
import queue
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Callable


class ProcessRunner:
    """Runs one project process at a time and streams output without blocking on idle pipes."""

    def __init__(self) -> None:
        self.process: subprocess.Popen[str] | None = None
        self._lock = threading.RLock()

    def run_file(self, file_path: Path, cwd: Path, on_output: Callable[[str], None]) -> int:
        suffix = file_path.suffix.lower()
        if suffix == ".py":
            command = [sys.executable, str(file_path)]
        elif suffix in {".bat", ".cmd"}:
            command = [os.environ.get("COMSPEC", "cmd.exe"), "/c", str(file_path)]
        elif suffix == ".ps1":
            command = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(file_path)]
        elif suffix in {".html", ".htm"}:
            return 0
        else:
            raise ValueError(f"Nie znam sposobu uruchomienia pliku {suffix or '(bez rozszerzenia)'}. Użyj pola polecenia.")
        return self.run_command(command, cwd, on_output)

    def run_command_text(self, command: str, cwd: Path, on_output: Callable[[str], None], timeout: int | None = 180) -> int:
        return self.run_command(command, cwd, on_output, shell=True, timeout=timeout)

    def run_command(
        self,
        command: list[str] | str,
        cwd: Path,
        on_output: Callable[[str], None],
        shell: bool = False,
        timeout: int | None = 180,
    ) -> int:
        with self._lock:
            if self.process and self.process.poll() is None:
                raise RuntimeError("Poprzedni proces nadal działa. Najpierw go zatrzymaj.")
            self.process = subprocess.Popen(
                command,
                cwd=str(cwd),
                shell=shell,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
                creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0),
            )
            process = self.process

        assert process.stdout is not None
        output_queue: queue.Queue[str | None] = queue.Queue()

        def pump_output() -> None:
            try:
                for line in process.stdout:
                    output_queue.put(line.rstrip("\r\n"))
            finally:
                output_queue.put(None)

        reader = threading.Thread(target=pump_output, name="LocalCodeStudio-stdout", daemon=True)
        reader.start()
        deadline = time.monotonic() + timeout if timeout is not None else None
        stream_closed = False
        try:
            while True:
                if deadline is not None and time.monotonic() >= deadline and process.poll() is None:
                    self.stop()
                    raise TimeoutError(f"Proces przekroczył limit {timeout} sekund.")
                try:
                    item = output_queue.get(timeout=0.1)
                    if item is None:
                        stream_closed = True
                    else:
                        on_output(item)
                except queue.Empty:
                    pass

                code = process.poll()
                if code is not None and stream_closed:
                    return code
        finally:
            try:
                process.stdout.close()
            except Exception:
                pass
            with self._lock:
                if self.process is process:
                    self.process = None

    def stop(self) -> None:
        with self._lock:
            process = self.process
        if process and process.poll() is None:
            try:
                if os.name == "nt":
                    process.send_signal(getattr(signal_module(), "CTRL_BREAK_EVENT", signal_module().SIGTERM))
                else:
                    process.terminate()
            except Exception:
                process.terminate()
            try:
                process.wait(timeout=4)
            except subprocess.TimeoutExpired:
                process.kill()
                try:
                    process.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    pass


def signal_module():
    import signal
    return signal
