#!/usr/bin/env python3
"""
Custom Statusline for Antigravity CLI (agy)
Displays token consumption (% Day/5h, % Week) in English without emojis,
positioned at the bottom right immediately to the left of the active model.

Compatible with Python 3.7+ (works out of the box with macOS system Python 3.9).
Includes built-in installer and command validation:
  python3 statusline.py on | enable     # Enable (and repair command path in settings.json)
  python3 statusline.py off | disable   # Disable statusline in settings.json
  python3 statusline.py reset | delete  # Remove from settings.json & restore default
  python3 statusline.py --install       # Copy to ~/.gemini/antigravity-cli/ & configure settings.json
  python3 statusline.py --install-here  # Run directly from current path & configure settings.json
  python3 statusline.py --uninstall     # Remove from settings.json & delete installed script
  python3 statusline.py --test          # Preview statusline in terminal
  python3 statusline.py --help          # Show this help message
"""
from __future__ import annotations

import json
import os
import re
import shutil
import stat
import sys

AGY_DIR = os.path.expanduser("~/.gemini/antigravity-cli")
INSTALLED_SCRIPT_PATH = os.path.join(AGY_DIR, "statusline.py")
SETTINGS_PATH = os.path.join(AGY_DIR, "settings.json")

RESERVED_COMMANDS = (
    "on",
    "enable",
    "off",
    "disable",
    "reset",
    "delete",
    "--install",
    "--install-here",
    "--uninstall",
    "--test",
    "--help",
    "-h",
)


def strip_ansi(text: str) -> str:
    """Removes ANSI escape codes to measure true printable length."""
    return re.sub(r"\x1b\[[0-9;]*[a-zA-Z]", "", text)


def format_percentage(pct: float | None) -> str:
    """Formats percentage with color coding based on usage thresholds."""
    if pct is None:
        return "\033[90m--%\033[0m"

    if pct < 50.0:
        color = "\033[32m"       # Green (< 50%)
    elif pct < 80.0:
        color = "\033[33m"       # Yellow (50% - 80%)
    elif pct < 95.0:
        color = "\033[31m"       # Red (80% - 95%)
    else:
        color = "\033[1;31m"     # Bold Red (>= 95%)

    return f"{color}{pct:.1f}%\033[0m"


def render_statusline(data: dict) -> str:
    """Builds the formatted ANSI statusline string from an agy JSON payload."""
    # 1. Terminal width
    width = data.get("terminal_width") or 80

    # 2. Model information
    model_info = data.get("model") or {}
    model_name = model_info.get("display_name") or model_info.get("id") or "Antigravity"
    model_lower = model_name.lower()

    # Determine whether active model is 3rd-party (Claude/GPT) or native (Gemini)
    is_3p = any(k in model_lower for k in ["claude", "opus", "sonnet", "3p", "haiku", "gpt"])

    # 3. Quota parsing (Daily/5h & Weekly)
    quota = data.get("quota") or {}

    day_key = "3p-5h" if is_3p else "gemini-5h"
    week_key = "3p-weekly" if is_3p else "gemini-weekly"

    # Daily / 5h quota (note: Go omits remaining_fraction via omitempty when it is 0.0)
    day_rem = None
    if day_key in quota and isinstance(quota[day_key], dict) and not quota[day_key].get("disabled"):
        day_rem = quota[day_key].get("remaining_fraction", 0.0)
    else:
        for k, v in quota.items():
            if ("5h" in k or "day" in k or "daily" in k) and isinstance(v, dict) and not v.get("disabled"):
                day_rem = v.get("remaining_fraction", 0.0)
                break

    # Weekly quota
    week_rem = None
    if week_key in quota and isinstance(quota[week_key], dict) and not quota[week_key].get("disabled"):
        week_rem = quota[week_key].get("remaining_fraction", 0.0)
    else:
        for k, v in quota.items():
            if ("week" in k or "weekly" in k) and isinstance(v, dict) and not v.get("disabled"):
                week_rem = v.get("remaining_fraction", 0.0)
                break

    day_used = ((1.0 - day_rem) * 100.0) if day_rem is not None else None
    week_used = ((1.0 - week_rem) * 100.0) if week_rem is not None else None

    # 4. Construct Left Side (Status & Directory/Branch in English)
    state = data.get("agent_state", "idle")
    state_badge = "\033[90m○ idle\033[0m" if state == "idle" else "\033[32m● active\033[0m"

    vcs = data.get("vcs") or {}
    branch = vcs.get("branch")

    workspace = data.get("workspace") or {}
    cwd = data.get("cwd") or workspace.get("current_dir", "")
    folder_name = cwd.rstrip("/").split("/")[-1] if cwd else "workspace"

    if branch:
        left_text = f" {state_badge} \033[2m{folder_name}\033[0m \033[36m({branch})\033[0m"
    else:
        left_text = f" {state_badge} \033[2m{folder_name}\033[0m"

    # 5. Construct Right Side (Tokens indicator in English without emojis + Model badge)
    day_str = format_percentage(day_used)
    week_str = format_percentage(week_used)

    model_badge = f"\033[1;34m[{model_name}]\033[0m "

    # Choose full vs compact text based on terminal width
    if width >= 85:
        tokens_indicator = f"\033[90m[Day:\033[0m {day_str} \033[90m| Week:\033[0m {week_str}\033[90m]\033[0m"
    else:
        tokens_indicator = f"\033[90m[D:\033[0m {day_str} \033[90m| W:\033[0m {week_str}\033[90m]\033[0m"

    right_text = f"{tokens_indicator}  {model_badge}"

    # 6. Alignment & Width calculation
    plain_left = strip_ansi(left_text)
    plain_right = strip_ansi(right_text)

    spacing = width - len(plain_left) - len(plain_right)

    # Fallbacks for narrower terminals
    if spacing < 1:
        left_text = f" {state_badge}"
        plain_left = strip_ansi(left_text)
        spacing = width - len(plain_left) - len(plain_right)

    if spacing < 1:
        tokens_indicator = f"\033[90m[\033[0m{day_str}\033[90m|\033[0m{week_str}\033[90m]\033[0m"
        right_text = f"{tokens_indicator} {model_badge}"
        plain_right = strip_ansi(right_text)
        spacing = width - len(plain_left) - len(plain_right)

    if spacing < 1:
        spacing = 1

    return left_text + (" " * spacing) + right_text


def make_executable(path: str) -> None:
    """Adds executable permissions (chmod +x) to the given file."""
    current_mode = os.stat(path).st_mode
    os.chmod(path, current_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def sample_payload() -> dict:
    """Returns a sample payload for testing and previewing the statusline."""
    try:
        cols = shutil.get_terminal_size((100, 20)).columns
    except Exception:
        cols = 100
    return {
        "terminal_width": max(cols, 80),
        "agent_state": "active",
        "cwd": os.getcwd(),
        "vcs": {"branch": "main"},
        "model": {"display_name": "Gemini 2.5 Pro"},
        "quota": {
            "gemini-5h": {"remaining_fraction": 0.855},
            "gemini-weekly": {
                "remaining_fraction": 0.58,
                "reset_time": "2099-01-01T00:00:00Z",
            },
        },
    }


def install(in_place: bool = False) -> int:
    """Installs statusline.py and updates ~/.gemini/antigravity-cli/settings.json."""
    src_path = os.path.abspath(__file__)
    target_path = src_path if in_place else INSTALLED_SCRIPT_PATH
    command_str = src_path if in_place else "~/.gemini/antigravity-cli/statusline.py"

    try:
        os.makedirs(AGY_DIR, exist_ok=True)
        if not in_place and os.path.abspath(src_path) != os.path.abspath(target_path):
            shutil.copy2(src_path, target_path)
        make_executable(target_path)

        settings_data = {}
        if os.path.exists(SETTINGS_PATH):
            with open(SETTINGS_PATH, "r", encoding="utf-8") as f:
                content = f.read().strip()
                if content:
                    settings_data = json.loads(content)

        settings_data["statusLine"] = {
            "type": "command",
            "command": command_str,
            "enabled": True,
            "padding": 0,
            "stack_with_default": False,
        }

        with open(SETTINGS_PATH, "w", encoding="utf-8") as f:
            json.dump(settings_data, f, indent=2)
            f.write("\n")

        print(f"✔ Script configurado en: {target_path}")
        print(f"✔ Ajustes actualizados en: {SETTINGS_PATH}")
        print("\nVista previa:")
        print(render_statusline(sample_payload()))
        return 0
    except OSError as exc:
        try:
            make_executable(src_path)
        except Exception:
            pass
        print(f"⚠ El entorno actual bloqueó el acceso directo a {AGY_DIR} ({exc}).", file=sys.stderr)
        print(f"Puedes activarlo directamente dentro de agy ejecutando:\n  /statusline {src_path}", file=sys.stderr)
        return 1


def uninstall() -> int:
    """Removes statusLine from settings.json and cleans up the installed script."""
    try:
        if os.path.exists(SETTINGS_PATH):
            with open(SETTINGS_PATH, "r", encoding="utf-8") as f:
                content = f.read().strip()
                settings_data = json.loads(content) if content else {}
            if "statusLine" in settings_data:
                del settings_data["statusLine"]
                with open(SETTINGS_PATH, "w", encoding="utf-8") as f:
                    json.dump(settings_data, f, indent=2)
                    f.write("\n")
                print(f"✔ Clave 'statusLine' eliminada de {SETTINGS_PATH}")

        if os.path.exists(INSTALLED_SCRIPT_PATH) and os.path.abspath(__file__) != os.path.abspath(INSTALLED_SCRIPT_PATH):
            os.remove(INSTALLED_SCRIPT_PATH)
            print(f"✔ Archivo eliminado: {INSTALLED_SCRIPT_PATH}")

        print("✔ Desinstalación completada.")
        return 0
    except OSError as exc:
        print(f"⚠ Permiso denegado al modificar {AGY_DIR} ({exc}).", file=sys.stderr)
        print("Ejecuta dentro de agy: /statusline reset", file=sys.stderr)
        return 1


def set_enabled(enabled: bool) -> int:
    """Enables or disables statusLine in settings.json and repairs the command path if corrupted."""
    try:
        os.makedirs(AGY_DIR, exist_ok=True)
        settings_data = {}
        if os.path.exists(SETTINGS_PATH):
            with open(SETTINGS_PATH, "r", encoding="utf-8") as f:
                content = f.read().strip()
                if content:
                    settings_data = json.loads(content)

        target_cmd = (
            "~/.gemini/antigravity-cli/statusline.py"
            if os.path.exists(INSTALLED_SCRIPT_PATH)
            else os.path.abspath(__file__)
        )

        status_cfg = settings_data.get("statusLine")
        if not isinstance(status_cfg, dict):
            status_cfg = {}

        # Repair command if missing or corrupted by a typo in '/statusline <typo>'
        current_cmd = status_cfg.get("command", "")
        expanded_cmd = os.path.expanduser(current_cmd) if current_cmd else ""
        if not current_cmd or (not os.path.exists(expanded_cmd) and "statusline.py" not in current_cmd):
            status_cfg["command"] = target_cmd

        status_cfg["type"] = "command"
        status_cfg["enabled"] = enabled
        status_cfg.setdefault("padding", 0)
        status_cfg.setdefault("stack_with_default", False)
        settings_data["statusLine"] = status_cfg

        with open(SETTINGS_PATH, "w", encoding="utf-8") as f:
            json.dump(settings_data, f, indent=2)
            f.write("\n")

        state_label = "activado" if enabled else "desactivado"
        print(f"✔ Statusline {state_label} ({status_cfg['command']}).")
        return 0
    except OSError as exc:
        print(f"⚠ Permiso denegado al modificar {SETTINGS_PATH} ({exc}).", file=sys.stderr)
        return 1


def main() -> None:
    args = sys.argv[1:]

    if args:
        invalid_args = [a for a in args if a not in RESERVED_COMMANDS]
        if invalid_args or len(args) > 1:
            bad = invalid_args[0] if invalid_args else " ".join(args)
            print(
                f"✖ Error: '{bad}' no es un comando válido.\n"
                f"Palabras clave permitidas: {', '.join(RESERVED_COMMANDS)}",
                file=sys.stderr,
            )
            sys.exit(1)

        cmd = args[0]
        if cmd in ("--install",):
            sys.exit(install(in_place=False))
        if cmd in ("--install-here",):
            sys.exit(install(in_place=True))
        if cmd in ("on", "enable"):
            sys.exit(set_enabled(True))
        if cmd in ("off", "disable"):
            sys.exit(set_enabled(False))
        if cmd in ("--uninstall", "reset", "delete"):
            sys.exit(uninstall())
        if cmd in ("--test",):
            sys.stdout.write(render_statusline(sample_payload()) + "\n")
            sys.stdout.flush()
            sys.exit(0)
        if cmd in ("--help", "-h"):
            print(__doc__.strip())
            sys.exit(0)

    # If executed directly in an interactive terminal without arguments (no piped stdin),
    # show a preview and installation hints instead of hanging on stdin.read().
    if sys.stdin.isatty():
        print("Vista previa de agy-statusline:")
        print(render_statusline(sample_payload()))
        print("\nOpciones de instalación rápida:")
        print("  python3 statusline.py --install       # Copia a ~/.gemini/antigravity-cli/ y activa en settings.json")
        print("  python3 statusline.py --install-here  # Usa el script en su ubicación actual y activa en settings.json")
        print("  python3 statusline.py on | off        # Activa o desactiva la barra (repara la ruta si se dañó)")
        print("  python3 statusline.py --uninstall     # Desinstala y restaura la barra por defecto")
        sys.exit(0)

    try:
        raw_input = sys.stdin.read()
        if not raw_input.strip():
            sys.exit(0)
        data = json.loads(raw_input)
        sys.stdout.write(render_statusline(data))
        sys.stdout.flush()
    except Exception:
        sys.exit(0)


if __name__ == "__main__":
    main()
