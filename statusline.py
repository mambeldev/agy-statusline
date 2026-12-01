#!/usr/bin/env python3
"""
Custom Statusline for Antigravity CLI (agy)
Displays token consumption and quota reset timers (% Day/5h, % Week) in English
without emojis, positioned at the bottom right immediately to the left of the active model.

Compatible with Python 3.7+ (works out of the box with macOS system Python 3.9).
Commands (via `agy-statusline <cmd>` or `python3 statusline.py <cmd>`):
  install   | --install       Copy to ~/.gemini/antigravity-cli/, link `agy-statusline` & configure settings.json
              --install-here  Run directly from current file path & configure settings.json
  update    | --update        Download and install the latest version from GitHub
  on        | enable          Enable statusline (and repair command path in settings.json)
  off       | disable         Disable statusline in settings.json
  uninstall | --uninstall     Remove from settings.json & delete installed files
  test      | --test          Preview statusline in terminal
  version   | --version       Show current version
  help      | --help          Show this help message
"""
from __future__ import annotations

import datetime
import hashlib
import json
import os
import re
import shutil
import ssl
import stat
import sys
import urllib.error
import urllib.request

__version__ = "1.3.0"

RAW_UPDATE_URL = "https://raw.githubusercontent.com/mambeldev/agy-statusline/main/statusline.py"
AGY_DIR = os.path.expanduser("~/.gemini/antigravity-cli")
INSTALLED_SCRIPT_PATH = os.path.join(AGY_DIR, "statusline.py")
SETTINGS_PATH = os.path.join(AGY_DIR, "settings.json")
LOCAL_BIN_DIR = os.path.expanduser("~/.local/bin")
CLI_SYMLINK_PATH = os.path.join(LOCAL_BIN_DIR, "agy-statusline")

RESERVED_COMMANDS = (
    "install",
    "--install",
    "--install-here",
    "update",
    "--update",
    "on",
    "enable",
    "off",
    "disable",
    "reset",
    "delete",
    "uninstall",
    "--uninstall",
    "test",
    "--test",
    "version",
    "--version",
    "-v",
    "help",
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


WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
_ISO_TIMESTAMP_RE = re.compile(
    r"^(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2}):(\d{2})(?:\.(\d+))?(Z|[+-]\d{2}:?\d{2})$"
)


def parse_reset_time(ts: str | None) -> datetime.datetime | None:
    """Parses an ISO-8601 / RFC3339 timestamp string into a timezone-aware datetime (Python 3.7+ safe)."""
    if not ts or not isinstance(ts, str):
        return None
    match = _ISO_TIMESTAMP_RE.match(ts.strip())
    if not match:
        return None
    year, month, day, hour, minute, second, frac, tz_str = match.groups()
    microsecond = int((frac + "000000")[:6]) if frac else 0
    if tz_str == "Z":
        tz = datetime.timezone.utc
    else:
        sign = 1 if tz_str[0] == "+" else -1
        digits = tz_str[1:].replace(":", "")
        offset_mins = int(digits[:2]) * 60 + int(digits[2:4])
        tz = datetime.timezone(datetime.timedelta(minutes=sign * offset_mins))
    try:
        return datetime.datetime(
            int(year),
            int(month),
            int(day),
            int(hour),
            int(minute),
            int(second),
            microsecond,
            tzinfo=tz,
        )
    except ValueError:
        return None


def format_countdown(total_seconds: float) -> str:
    """Formats positive remaining seconds as compact 'XhYm', 'Xh', or 'Ym'."""
    if total_seconds <= 0:
        return ""
    total_mins = max(1, int(total_seconds // 60))
    hours, mins = divmod(total_mins, 60)
    if hours > 0 and mins > 0:
        return f"{hours}h{mins}m"
    if hours > 0:
        return f"{hours}h"
    return f"{mins}m"


def format_day_reset(reset_str: str | None, now: datetime.datetime | None = None) -> str:
    """Formats daily/5h reset time as ' (2h15m)' in dim gray, or '' if unavailable/expired."""
    reset_dt = parse_reset_time(reset_str)
    if reset_dt is None:
        return ""
    now_utc = now or datetime.datetime.now(datetime.timezone.utc)
    delta_secs = (reset_dt - now_utc).total_seconds()
    countdown = format_countdown(delta_secs)
    return f" \033[90m({countdown})\033[0m" if countdown else ""


def format_week_reset(reset_str: str | None, now: datetime.datetime | None = None) -> str:
    """Formats weekly reset as ' (Fri)' in local time, or ' (Today 18h5m)' if resetting today."""
    reset_dt = parse_reset_time(reset_str)
    if reset_dt is None:
        return ""
    now_utc = now or datetime.datetime.now(datetime.timezone.utc)
    delta_secs = (reset_dt - now_utc).total_seconds()
    if delta_secs <= 0:
        return ""
    local_tz = (
        now.tzinfo
        if (now is not None and now.tzinfo is not None and now.tzinfo != datetime.timezone.utc)
        else datetime.datetime.now().astimezone().tzinfo
    )
    now_local = now_utc.astimezone(local_tz)
    reset_local = reset_dt.astimezone(local_tz)
    if reset_local.date() == now_local.date():
        countdown = format_countdown(delta_secs)
        return f" \033[90m(Today {countdown})\033[0m" if countdown else ""
    weekday = WEEKDAYS[reset_local.weekday()]
    return f" \033[90m({weekday})\033[0m"


def render_statusline(data: dict, now: datetime.datetime | None = None) -> str:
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
    day_reset = None
    if day_key in quota and isinstance(quota[day_key], dict) and not quota[day_key].get("disabled"):
        day_rem = quota[day_key].get("remaining_fraction", 0.0)
        day_reset = quota[day_key].get("reset_time")
    else:
        for k, v in quota.items():
            if ("5h" in k or "day" in k or "daily" in k) and isinstance(v, dict) and not v.get("disabled"):
                day_rem = v.get("remaining_fraction", 0.0)
                day_reset = v.get("reset_time")
                break

    # Weekly quota
    week_rem = None
    week_reset = None
    if week_key in quota and isinstance(quota[week_key], dict) and not quota[week_key].get("disabled"):
        week_rem = quota[week_key].get("remaining_fraction", 0.0)
        week_reset = quota[week_key].get("reset_time")
    else:
        for k, v in quota.items():
            if ("week" in k or "weekly" in k) and isinstance(v, dict) and not v.get("disabled"):
                week_rem = v.get("remaining_fraction", 0.0)
                week_reset = v.get("reset_time")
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
    day_time = format_day_reset(day_reset, now=now)
    week_time = format_week_reset(week_reset, now=now)

    model_badge = f"\033[1;34m[{model_name}]\033[0m "

    full_tokens = f"\033[90m[Day:\033[0m {day_str}{day_time} \033[90m/ Week:\033[0m {week_str}{week_time}\033[90m]\033[0m"
    short_tokens = f"\033[90m[D:\033[0m {day_str}{day_time} \033[90m/ W:\033[0m {week_str}{week_time}\033[90m]\033[0m"
    no_time_tokens = f"\033[90m[D:\033[0m {day_str} \033[90m/ W:\033[0m {week_str}\033[90m]\033[0m"
    minimal_tokens = f"\033[90m[\033[0m{day_str}\033[90m/\033[0m{week_str}\033[90m]\033[0m"

    tokens_indicator = full_tokens if width >= 95 else short_tokens
    right_text = f"{tokens_indicator}  {model_badge}"

    # 6. Alignment & Width calculation with progressive fallbacks
    plain_left = strip_ansi(left_text)
    plain_right = strip_ansi(right_text)
    spacing = width - len(plain_left) - len(plain_right)

    # Fallback 1: Switch Day/Week labels to D/W while keeping reset times & folder/branch
    if spacing < 1 and tokens_indicator != short_tokens:
        tokens_indicator = short_tokens
        right_text = f"{tokens_indicator}  {model_badge}"
        plain_right = strip_ansi(right_text)
        spacing = width - len(plain_left) - len(plain_right)

    # Fallback 2: Hide folder/branch on left while keeping D/W + reset times
    if spacing < 1:
        left_text = f" {state_badge}"
        plain_left = strip_ansi(left_text)
        spacing = width - len(plain_left) - len(plain_right)

    # Fallback 3: Drop reset times if terminal is still too narrow
    if spacing < 1:
        tokens_indicator = no_time_tokens
        right_text = f"{tokens_indicator}  {model_badge}"
        plain_right = strip_ansi(right_text)
        spacing = width - len(plain_left) - len(plain_right)

    # Fallback 4: Minimal percentages only
    if spacing < 1:
        right_text = f"{minimal_tokens} {model_badge}"
        plain_right = strip_ansi(right_text)
        spacing = width - len(plain_left) - len(plain_right)

    if spacing < 1:
        spacing = 1

    return left_text + (" " * spacing) + right_text


def make_executable(path: str) -> None:
    """Adds executable permissions (chmod +x) to the given file."""
    current_mode = os.stat(path).st_mode
    os.chmod(path, current_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def ensure_cli_symlink(target_path: str) -> bool:
    """Creates or updates ~/.local/bin/agy-statusline symlink pointing to target_path."""
    try:
        os.makedirs(LOCAL_BIN_DIR, exist_ok=True)
        tmp_link = CLI_SYMLINK_PATH + ".tmp"
        if os.path.lexists(tmp_link):
            os.remove(tmp_link)
        os.symlink(target_path, tmp_link)
        os.replace(tmp_link, CLI_SYMLINK_PATH)
        return True
    except OSError:
        return False


def sample_payload() -> dict:
    """Returns a sample payload for testing and previewing the statusline."""
    try:
        cols = shutil.get_terminal_size((100, 20)).columns
    except Exception:
        cols = 100
    now_utc = datetime.datetime.now(datetime.timezone.utc)
    day_reset = (now_utc + datetime.timedelta(hours=2, minutes=15, seconds=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
    week_reset = (now_utc + datetime.timedelta(days=3)).strftime("%Y-%m-%dT%H:%M:%SZ")
    return {
        "terminal_width": max(cols, 100),
        "agent_state": "active",
        "cwd": os.getcwd(),
        "vcs": {"branch": "main"},
        "model": {"display_name": "Gemini 2.5 Pro"},
        "quota": {
            "gemini-5h": {
                "remaining_fraction": 0.855,
                "reset_time": day_reset,
            },
            "gemini-weekly": {
                "remaining_fraction": 0.58,
                "reset_time": week_reset,
            },
        },
    }


def install(in_place: bool = False) -> int:
    """Installs statusline.py, creates CLI symlink, and updates settings.json."""
    src_path = os.path.realpath(os.path.abspath(__file__))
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

        linked = ensure_cli_symlink(target_path)

        print(f"✔ agy-statusline v{__version__} configurado en: {target_path}")
        print(f"✔ Ajustes actualizados en: {SETTINGS_PATH}")
        if linked:
            print(f"✔ Comando global disponible: agy-statusline (en {CLI_SYMLINK_PATH})")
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


def build_ssl_context() -> ssl.SSLContext:
    """Builds a verified SSL context compatible with macOS system and python.org builds."""
    ctx = ssl.create_default_context()
    if not ctx.get_ca_certs() and os.path.exists("/etc/ssl/cert.pem"):
        ctx.load_verify_locations(cafile="/etc/ssl/cert.pem")
    return ctx


def extract_version(source: str) -> str:
    """Extracts __version__ string from script source."""
    match = re.search(r'^__version__\s*=\s*["\']([^"\']+)["\']', source, re.MULTILINE)
    return match.group(1) if match else "unknown"


def update() -> int:
    """Downloads the latest statusline.py from GitHub and updates the installed script."""
    target_path = (
        INSTALLED_SCRIPT_PATH
        if os.path.exists(INSTALLED_SCRIPT_PATH)
        else os.path.realpath(os.path.abspath(__file__))
    )

    req = urllib.request.Request(
        RAW_UPDATE_URL,
        headers={
            "User-Agent": f"agy-statusline/{__version__}",
            "Cache-Control": "no-cache",
        },
    )

    try:
        with urllib.request.urlopen(req, timeout=10, context=build_ssl_context()) as resp:
            raw_bytes = resp.read()
    except urllib.error.URLError as exc:
        print(f"✖ Error al conectar con GitHub para actualizar: {exc}", file=sys.stderr)
        return 1

    try:
        new_source = raw_bytes.decode("utf-8")
    except UnicodeDecodeError:
        print("✖ Error: La respuesta descargada no es un archivo UTF-8 válido.", file=sys.stderr)
        return 1

    if not new_source.startswith("#!/usr/bin/env python3") or "def render_statusline(" not in new_source:
        print("✖ Error: El archivo descargado no parece una versión válida de agy-statusline.", file=sys.stderr)
        return 1

    remote_version = extract_version(new_source)

    current_bytes = b""
    if os.path.exists(target_path):
        try:
            with open(target_path, "rb") as f:
                current_bytes = f.read()
        except OSError:
            pass

    if hashlib.sha256(current_bytes).digest() == hashlib.sha256(raw_bytes).digest():
        ensure_cli_symlink(target_path)
        print(f"✔ Ya tienes la última versión instalada (v{remote_version}).")
        return 0

    try:
        os.makedirs(os.path.dirname(target_path), exist_ok=True)
        tmp_path = target_path + ".tmp"
        with open(tmp_path, "wb") as f:
            f.write(raw_bytes)
        make_executable(tmp_path)
        os.replace(tmp_path, target_path)
        ensure_cli_symlink(target_path)
    except OSError as exc:
        print(f"✖ No se pudo escribir la actualización en {target_path}: {exc}", file=sys.stderr)
        return 1

    if remote_version != __version__:
        print(f"✔ agy-statusline actualizado de v{__version__} a v{remote_version}.")
    else:
        print(f"✔ agy-statusline actualizado a la última revisión (v{remote_version}).")
    return 0


def uninstall() -> int:
    """Removes statusLine from settings.json and cleans up the installed script and symlink."""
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

        if os.path.lexists(CLI_SYMLINK_PATH):
            os.remove(CLI_SYMLINK_PATH)
            print(f"✔ Comando global eliminado: {CLI_SYMLINK_PATH}")

        if os.path.exists(INSTALLED_SCRIPT_PATH):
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
            else os.path.realpath(os.path.abspath(__file__))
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
                "Comandos permitidos: install, update, on, off, reset, uninstall, test, version, help",
                file=sys.stderr,
            )
            sys.exit(1)

        cmd = args[0]
        if cmd in ("install", "--install"):
            sys.exit(install(in_place=False))
        if cmd == "--install-here":
            sys.exit(install(in_place=True))
        if cmd in ("update", "--update"):
            sys.exit(update())
        if cmd in ("on", "enable"):
            sys.exit(set_enabled(True))
        if cmd in ("off", "disable"):
            sys.exit(set_enabled(False))
        if cmd in ("uninstall", "--uninstall", "reset", "delete"):
            sys.exit(uninstall())
        if cmd in ("test", "--test"):
            sys.stdout.write(render_statusline(sample_payload()) + "\n")
            sys.stdout.flush()
            sys.exit(0)
        if cmd in ("version", "--version", "-v"):
            print(f"agy-statusline v{__version__}")
            sys.exit(0)
        if cmd in ("help", "--help", "-h"):
            print(__doc__.strip())
            sys.exit(0)

    # If executed directly in an interactive terminal without arguments (no piped stdin),
    # show a preview and CLI commands instead of hanging on stdin.read().
    if sys.stdin.isatty():
        print(f"agy-statusline v{__version__} — Vista previa:")
        print(render_statusline(sample_payload()))
        print("\nComandos disponibles:")
        print("  agy-statusline update                 # Descarga e instala la última versión desde GitHub")
        print("  agy-statusline on | off               # Activa o desactiva la barra (repara la ruta si se dañó)")
        print("  agy-statusline test                   # Muestra una vista previa en la terminal")
        print("  agy-statusline uninstall              # Desinstala y restaura la barra por defecto")
        print("  python3 statusline.py --install       # Instala por primera vez en ~/.gemini/antigravity-cli/")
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
