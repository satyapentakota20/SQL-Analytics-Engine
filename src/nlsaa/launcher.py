import argparse
import json
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
import webbrowser

from nlsaa.paths import (
    DEFAULT_MODEL_16GB_OR_LESS,
    DEFAULT_MODEL_OVER_16GB,
    get_app_data_dir,
    get_config_path,
    get_heartbeat_path,
    load_app_config,
    save_app_config,
)

OLLAMA_BASE_URL = "http://127.0.0.1:11434"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def is_ollama_running(timeout: float = 1.0) -> bool:
    try:
        with urllib.request.urlopen(f"{OLLAMA_BASE_URL}/api/tags", timeout=timeout) as resp:
            return resp.status == 200
    except Exception:
        return False


def find_ollama_executable() -> str | None:
    found = shutil.which("ollama")
    if found:
        return found
    candidates = [
        Path.home() / "AppData" / "Local" / "Programs" / "Ollama" / "ollama.exe",
        Path("C:/Program Files/Ollama/ollama.exe"),
    ]
    for candidate in candidates:
        if candidate.exists():
            return str(candidate)
    return None


def start_ollama_if_needed(ollama_exe: str | None) -> subprocess.Popen | None:
    if is_ollama_running():
        return None
    if not ollama_exe:
        return None
    proc = subprocess.Popen(
        [ollama_exe, "serve"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=NO_WINDOW,
    )
    for _ in range(30):
        if is_ollama_running(timeout=0.8):
            return proc
        time.sleep(0.5)
    return proc


def is_model_installed(model_name: str) -> bool:
    try:
        with urllib.request.urlopen(f"{OLLAMA_BASE_URL}/api/tags", timeout=2.0) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            models = data.get("models", [])
            target = model_name.strip().lower()
            for item in models:
                name = str(item.get("name", "")).lower()
                if name == target or name.startswith(f"{target}:") or target.startswith(f"{name}:"):
                    return True
    except Exception:
        pass
    return False


def ensure_model_present(ollama_exe: str | None, model_name: str) -> None:
    if not ollama_exe or is_model_installed(model_name):
        return
    subprocess.run(
        [ollama_exe, "pull", model_name],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=NO_WINDOW,
        check=False,
    )


def resolve_app_py_path() -> Path:
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            candidate = Path(meipass) / "nlsaa" / "app.py"
            if candidate.exists():
                return candidate
    return Path(__file__).resolve().parent / "app.py"


def start_streamlit_server(app_path: Path, port: int) -> subprocess.Popen:
    if getattr(sys, "frozen", False):
        cmd = [
            sys.executable,
            "--run-streamlit",
            str(app_path),
            str(port),
        ]
    else:
        cmd = [
            sys.executable,
            "-m",
            "streamlit",
            "run",
            str(app_path),
            "--server.port",
            str(port),
            "--server.address",
            "127.0.0.1",
            "--server.headless",
            "true",
            "--global.developmentMode",
            "false",
            "--browser.gatherUsageStats",
            "false",
        ]

    return subprocess.Popen(
        cmd,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=NO_WINDOW,
    )


def wait_for_port(port: int, timeout: float = 25.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.5):
                return True
        except OSError:
            time.sleep(0.3)
    return False


def terminate_process_tree(proc: subprocess.Popen | None) -> None:
    if proc is None or proc.poll() is not None:
        return
    subprocess.run(
        ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=NO_WINDOW,
        check=False,
    )


def read_last_heartbeat() -> float | None:
    hb_path = get_heartbeat_path()
    if not hb_path.exists():
        return None
    try:
        data = json.loads(hb_path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and data.get("active"):
            return float(data.get("last_seen", 0.0))
    except Exception:
        return None
    return None


def clear_heartbeat() -> None:
    hb_path = get_heartbeat_path()
    if hb_path.exists():
        try:
            hb_path.unlink()
        except Exception:
            pass


def apply_ram_tier_if_specified(ram_tier: str | None) -> None:
    if not ram_tier:
        return
    normalized = ram_tier.strip().lower()
    cfg = load_app_config()
    if normalized in ("<=16gb", "16gb_or_less", "low", "16gb"):
        cfg["ram_tier"] = "16gb_or_less"
        cfg["model_name"] = DEFAULT_MODEL_16GB_OR_LESS
    else:
        cfg["ram_tier"] = "over_16gb"
        cfg["model_name"] = DEFAULT_MODEL_OVER_16GB
    save_app_config(cfg)


def monitor_until_tab_closed(
    streamlit_proc: subprocess.Popen,
    spawned_ollama_proc: subprocess.Popen | None,
    grace_seconds: float = 12.0,
    startup_grace: float = 35.0,
) -> None:
    start_time = time.time()
    last_seen_heartbeat: float | None = None

    try:
        while True:
            if streamlit_proc.poll() is not None:
                break

            now = time.time()
            hb = read_last_heartbeat()
            if hb is not None and hb > 0:
                last_seen_heartbeat = hb

            if last_seen_heartbeat is not None:
                if (now - last_seen_heartbeat) > grace_seconds:
                    break
            elif (now - start_time) > startup_grace:
                break

            time.sleep(2.0)
    finally:
        terminate_process_tree(streamlit_proc)
        terminate_process_tree(spawned_ollama_proc)
        clear_heartbeat()


def main() -> None:
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--setup-only", action="store_true")
    parser.add_argument("--ram-tier", type=str, default=None)
    parser.add_argument("--run-streamlit", nargs=2, metavar=("APP_PATH", "PORT"), default=None)
    args, _ = parser.parse_known_args()

    get_app_data_dir()
    if not get_config_path().exists():
        save_app_config(load_app_config())
    apply_ram_tier_if_specified(args.ram_tier)

    if args.run_streamlit:
        from streamlit.web import cli as stcli

        app_file, port_str = args.run_streamlit
        sys.argv = [
            "streamlit",
            "run",
            app_file,
            "--server.port",
            port_str,
            "--server.address",
            "127.0.0.1",
            "--server.headless",
            "true",
            "--global.developmentMode",
            "false",
            "--browser.gatherUsageStats",
            "false",
        ]
        sys.exit(stcli.main())

    cfg = load_app_config()
    model_name = str(cfg.get("model_name") or DEFAULT_MODEL_OVER_16GB)
    ollama_exe = find_ollama_executable()
    spawned_ollama = start_ollama_if_needed(ollama_exe)
    ensure_model_present(ollama_exe, model_name)

    if args.setup_only:
        terminate_process_tree(spawned_ollama)
        return

    clear_heartbeat()
    port = find_free_port()
    app_path = resolve_app_py_path()
    streamlit_proc = start_streamlit_server(app_path, port)

    if wait_for_port(port):
        webbrowser.open(f"http://127.0.0.1:{port}")

    monitor_until_tab_closed(
        streamlit_proc=streamlit_proc,
        spawned_ollama_proc=spawned_ollama,
    )


if __name__ == "__main__":
    main()
