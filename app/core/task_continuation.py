from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

_CONTEXT_ERROR_MARKERS = (
    "context length", "context window", "maximum context", "prompt is too long",
    "input length", "too many tokens", "exceeds the context", "num_ctx",
    "context overflow", "request too large",
)


def is_context_overflow_error(error: BaseException | str) -> bool:
    message = str(error).casefold()
    return any(marker in message for marker in _CONTEXT_ERROR_MARKERS)


def _clip(value: str, limit: int) -> str:
    value = str(value or "").strip()
    if len(value) <= limit:
        return value
    return value[: max(0, limit - 24)] + "\n…[fragment skrócony]…"


def compact_messages_for_continuation(
    messages: list[dict[str, Any]],
    *,
    task_goal: str,
    action_notes: list[str],
    files_written: list[str],
    continuation_number: int,
    files_read: list[str] | None = None,
    read_summaries: dict[str, str] | None = None,
    max_chars: int = 15000,
) -> list[dict[str, str]]:
    """Rebuild a valid, compact conversation after a context-window overflow.

    Tool-call message pairs are deliberately not copied, because truncating one side
    of a tool exchange can produce an invalid Ollama conversation. Their outcomes are
    represented by the durable action log instead.
    """
    system = next((str(item.get("content", "")) for item in messages if item.get("role") == "system"), "")
    goal_limit = max(1200, min(2400, int(max_chars * 0.22)))
    user_goal = _clip(task_goal, goal_limit)
    recent: list[str] = []
    # Keep only the most useful conversational fragments, not images or tool protocol.
    for item in messages[-8:]:
        role = str(item.get("role", ""))
        if role not in {"user", "assistant"} or item.get("tool_calls") or item.get("images"):
            continue
        content = str(item.get("content", "")).strip()
        if not content or content == user_goal:
            continue
        recent.append(f"[{role.upper()}] {_clip(content, 650)}")
    actions = "\n".join(f"- {_clip(item, 360)}" for item in action_notes[-8:]) or "- Brak zakończonych działań narzędziowych."
    written = _clip(", ".join(files_written[-24:]) or "Brak potwierdzonych zapisów plików.", 900)
    read_files = list(files_read or [])[-30:]
    read_files_text = _clip(", ".join(read_files) or "Brak", 1000)
    summaries = read_summaries or {}
    summary_blocks = [
        f"### {path}\n{_clip(content, 1100)}"
        for path, content in list(summaries.items())[-6:]
        if content
    ]
    last_next = ""
    if action_notes:
        last_note = str(action_notes[-1])
        if "NASTĘPNY ETAP:" in last_note:
            last_next = last_note.split("NASTĘPNY ETAP:", 1)[1].strip()[:500]
    snapshot = (
        f"KONTYNUACJA ZADANIA — podejście {continuation_number}.\n"
        "Nie zaczynaj od nowa i nie powtarzaj wykonanych czynności. Kontynuuj od kolejnego niewykonanego kroku.\n\n"
        f"PIERWOTNY CEL UŻYTKOWNIKA:\n{user_goal}\n\n"
        f"OSTATNI POTWIERDZONY NASTĘPNY ETAP:\n{last_next or 'Ustal na podstawie dziennika działań i aktualnych plików.'}\n\n"
        f"POTWIERDZONE DZIAŁANIA (ostatnie):\n{actions}\n\n"
        f"PLIKI ZAPISANE DO TEJ PORY:\n{written}\n\n"
        f"PLIKI JUŻ ODCZYTANE (NIE ODCZYTUJ PONOWNIE BEZ KONKRETNEJ POTRZEBY):\n{read_files_text}\n\n"
        "ZAPAMIĘTANE FRAGMENTY ODCZYTANYCH PLIKÓW:\n" + ("\n\n".join(summary_blocks) or "Brak zapisanych fragmentów.") + "\n\n"
        "OSTATNI KONTEKST ROZMOWY:\n" + ("\n\n".join(recent[-3:]) or "Brak dodatkowego tekstu.") + "\n\n"
        "ZASADA KONTYNUACJI: wykorzystaj checkpoint i już odczytane dokumenty. Nie wracaj do początku, "
        "nie czytaj ponownie PRODUCT_BRIEF.md, TECHNICAL_BLUEPRINT.md ani MVP_ROADMAP.md, jeśli są na liście odczytanych. "
        "Porównaj stan kodu z roadmapą i wykonaj następny konkretny, niewykonany krok. Nie kończ zadania samym opisem planu. "
        "Jeśli tryb kodowania jest aktywny, zapisz rzeczywiste pliki albo zapisz checkpoint z dokładnym blokerem."
    )
    # The combined system + snapshot prompt is bounded below using max_chars.
    # System instructions can themselves contain a long memory and file list.
    # Treat max_chars as the combined prompt budget, not as the snapshot budget alone.
    # This keeps compaction useful even for smaller 4K/8K model contexts.
    system_limit = max(2200, min(7000, int(max_chars * 0.34)))
    if len(system) > system_limit:
        head = system[: int(system_limit * 0.64)]
        tail = system[-int(system_limit * 0.32):]
        system = head + "\n\n[…skrócono środkową część kontekstu projektu…]\n\n" + tail
    continuation_rule = (
        "\n\nDODATKOWA ZASADA: traktuj poniższy raport kontynuacji jako aktualny checkpoint. "
        "Nie zaczynaj zadania od nowa; odtwórz stan z checkpointu. Nie odczytuj ponownie plików oznaczonych jako już odczytane. "
        "Wykonaj następny niewykonany krok roadmapy; nie kończ po samym odczycie dokumentacji."
    )
    compact_system = _clip(system.rstrip() + continuation_rule, system_limit + len(continuation_rule))
    snapshot_limit = max(2400, max_chars - len(compact_system) - 200)
    snapshot = _clip(snapshot, snapshot_limit)
    return [
        {"role": "system", "content": compact_system},
        {"role": "user", "content": snapshot},
    ]


def build_code_continuation_prompt(
    chat_history: list[dict[str, Any]], project_root: str | Path
) -> str:
    """Resolve an empty Koduj click only from an active task or live conversation.

    Archived project notes/workshop documents alone must not resurrect a cleared chat.
    """
    root = Path(project_root)
    agent_dir = root / ".agent"
    checkpoint_path = agent_dir / "ACTIVE_TASK.json"
    if checkpoint_path.is_file():
        try:
            checkpoint = json.loads(checkpoint_path.read_text(encoding="utf-8"))
            status = str(checkpoint.get("status", "")).casefold()
            goal = str(checkpoint.get("goal", "")).strip()
            if goal and status in {"active", "paused", "interrupted", "context_compacted"}:
                next_step = str(checkpoint.get("next_step", "")).strip()
                return (
                    "KONTYNUUJ ZAPISANE ZADANIE. Nie wymagaj nowego tekstu ode mnie. "
                    "Odczytaj `.agent/ACTIVE_TASK.json` jako checkpoint, wykorzystaj już odczytane dokumenty i wyniki narzędzi. "
                    "Nie czytaj ponownie plików wymienionych w polu files_read. Wybierz pierwszy niewykonany krok roadmapy "
                    "i wykonaj go konkretnie. Nie kończ zadania samym odczytem dokumentów ani opisem planu.\n\n"
                    f"CEL ZADANIA: {goal[:3500]}\nNASTĘPNY ETAP Z CHECKPOINTU: {next_step[:1000]}"
                )
        except (OSError, ValueError, TypeError):
            pass

    substantive_user_messages: list[str] = []
    for item in chat_history:
        if item.get("role") != "user":
            continue
        content = str(item.get("content", "")).strip()
        normalized = re.sub(r"\s+", " ", content).casefold()
        if len(content) >= 12 and normalized not in {"ok", "okej", "dobrze", "dzięki", "dzieki", "kontynuuj"}:
            substantive_user_messages.append(content)
    if not substantive_user_messages:
        return ""

    latest = substantive_user_messages[-1]
    docs = [
        name for name in ("PRODUCT_BRIEF.md", "TECHNICAL_BLUEPRINT.md", "MVP_ROADMAP.md")
        if (agent_dir / name).is_file()
    ]
    if docs:
        doc_list = ", ".join(f"`.agent/{name}`" for name in docs)
        return (
            "KONTYNUUJ REALIZACJĘ UZGODNIONEGO PROJEKTU na podstawie rozmowy i dokumentów. "
            "Przy pierwszym uruchomieniu odczytaj dokumenty warsztatu tylko raz. Następnie zapisz w checkpointach, "
            "które dokumenty przeczytałeś, przejdź do istniejącego kodu i roadmapy. Nie wracaj do odczytu dokumentów "
            "po kompresji kontekstu — korzystaj z checkpointu. Wybierz pierwszy niewykonany krok MVP_ROADMAP i wykonaj "
            "rzeczywistą implementację narzędziami zapisu. Nie uznawaj samego czytania dokumentów za zakończenie zadania. "
            "Nie uruchamiaj programu bez osobnego polecenia.\n\n"
            f"DOKUMENTY WARSZTATU: {doc_list}\nOSTATNIE UZGODNIONE POLECENIE: {latest[:2500]}"
        )
    return (
        "KONTYNUUJ NA PODSTAWIE DOTYCHCZASOWEJ ROZMOWY. Nie wymagaj nowego tekstu. "
        "Ustal ostatni uzgodniony cel i kontynuuj od kolejnego niewykonanego kroku. "
        "Jeśli poprzednio ustaliliśmy plan, nie pytaj ponownie o zgodę na start — przycisk Koduj jest zgodą na implementację. "
        "Po każdej operacji raportuj co zrobiłeś i jaki jest następny etap. Nie uruchamiaj programu bez osobnego polecenia.\n\n"
        f"OSTATNIE MERYTORYCZNE POLECENIE: {latest[:3000]}"
    )


def archive_active_task(memory_dir: str | Path) -> bool:
    """Archive an unfinished checkpoint so clearing chat cannot resurrect it."""
    root = Path(memory_dir)
    active = root / "ACTIVE_TASK.json"
    if not active.is_file():
        return False
    try:
        payload = json.loads(active.read_text(encoding="utf-8"))
        if not isinstance(payload, dict) or str(payload.get("status", "")).casefold() not in {
            "active", "paused", "interrupted", "context_compacted"
        }:
            return False
        payload["status"] = "archived"
        payload["archived_at"] = __import__("time").strftime("%Y-%m-%d %H:%M:%S")
        payload["archive_reason"] = "Użytkownik wyczyścił rozmowy; zadanie nie może wznowić się automatycznie."
        archive_dir = root / "tasks" / "archive"
        archive_dir.mkdir(parents=True, exist_ok=True)
        task_id = re.sub(r"[^A-Za-z0-9_-]", "_", str(payload.get("task_id", "task")))
        archive_path = archive_dir / f"{task_id}.json"
        archive_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        active.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        return True
    except (OSError, ValueError, TypeError):
        return False


def describe_agent_action(tool_name: str, arguments: dict[str, Any], result: str) -> tuple[str, str]:
    """Return concise user-visible 'what I did / next stage' text for an executed tool."""
    path = str(arguments.get("path", "")).strip()
    subpath = str(arguments.get("subpath", "")).strip()
    message = str(result or "").strip()
    lowered = message.casefold()
    failed = lowered.startswith((
        "odmowa", "błąd", "wystąpił błąd", "nie znaleziono", "nie udało", "nieobsługiwany",
        "nie można", "narzędzie zgłosiło", "error:", "failed:",
    )) or "zapisany częściowo" in lowered
    if tool_name in {"write_project_file", "write_project_files"}:
        files = [line.strip() for line in message.splitlines() if line.strip() and ("/" in line or "\\" in line)]
        what = "Zapisano pliki: " + (", ".join(files[:8]) if files else message[:220]) if not failed else "Próba zapisu nie zakończyła się poprawnie: " + message[:200]
        next_step = "Sprawdzę powiązane moduły i kompletność zmian, a potem przygotuję kolejny element implementacji." if not failed else "Poprawię format danych/ścieżkę i ponowię tylko nieudaną operację."
    elif tool_name == "read_project_file":
        what = (f"Odczytałem plik `{path}` ({len(message):,} znaków)." if not failed else f"Nie udało się odczytać `{path}`: {message[:160]}")
        next_step = (
            "Porównam zawartość z Blueprintem i Roadmapą, zapiszę najważniejsze ustalenia w checkpointcie i przejdę do konkretnego niewykonanego zadania; nie będę ponownie czytać tego samego pliku bez potrzeby."
            if not failed else "Sprawdzę format pliku i dobiorę właściwy sposób odczytu."
        )
    elif tool_name == "list_project_files":
        if failed:
            what = f"Nie udało się pobrać listy plików: {message[:180]}"
            next_step = "Sprawdzę ścieżkę projektu i uprawnienia, a następnie ponowię odczyt właściwego katalogu."
        else:
            what = f"Przejrzałem listę plików{(' w ' + subpath) if subpath else ''}: {max(0, len(message.splitlines()) - 1)} pozycji."
            next_step = "Wybiorę pliki kluczowe dla zadania i odczytam ich zawartość."
    elif tool_name == "search_project_text":
        if failed:
            what = f"Wyszukiwanie w projekcie nie powiodło się: {message[:180]}"
            next_step = "Skoryguję wzorzec lub zakres wyszukiwania i ponowię analizę."
        else:
            what = f"Przeszukałem projekt; wyników/wierszy: {max(0, len(message.splitlines()) - 1)}."
            next_step = "Przeanalizuję znalezione miejsca i zdecyduję, które moduły wymagają zmiany."
    elif tool_name == "run_project_command":
        match = re.search(r"Kod zakończenia:\s*(-?\d+)", message)
        code = match.group(1) if match else "nieznany"
        if failed:
            what = f"Nie udało się uruchomić polecenia: {message[:180]}"
            next_step = "Sprawdzę przyczynę odmowy lub błąd uruchomienia; nie będę zakładać, że program wystartował."
        else:
            what = f"Uruchomiłem polecenie; kod zakończenia: {code}."
            next_step = "Przeanalizuję wyjście i poprawię błędy." if code != "0" else "Zweryfikuję wynik i przejdę do następnego punktu planu."
    elif tool_name in {"capture_preview_screenshot", "inspect_preview", "preview_click", "preview_type"}:
        if failed:
            what = f"Akcja podglądu `{tool_name}` nie powiodła się: {message[:180]}"
            next_step = "Sprawdzę stan podglądu i uprawnienia, a następnie zdecyduję, czy ponowić akcję."
        else:
            what = f"Wykonałem akcję podglądu `{tool_name}`: {message[:180]}"
            next_step = "Sprawdzę rezultat wizualny i zdecyduję, czy potrzebna jest poprawka."
    elif tool_name == "read_attached_file":
        if failed:
            what = f"Nie udało się odczytać załącznika `{Path(path).name}`: {message[:180]}"
            next_step = "Sprawdzę format, zakres linii i ograniczenia pliku, a następnie dobiorę sposób odczytu."
        else:
            what = f"Odczytałem jawnie dołączony plik `{Path(path).name}` ({len(message):,} znaków)."
            next_step = "Uwzględnię zawartość załącznika w analizie i dalszej pracy."
    else:
        what = f"Wykonałem `{tool_name}`: {message[:180]}"
        next_step = "Przeanalizuję rezultat i wykonam kolejny krok zadania."
    return what, next_step
