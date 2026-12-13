from functools import lru_cache
import json
import os
from pathlib import Path


DEFAULT_MODEL_OVER_16GB = "qwen3.5:9b"
DEFAULT_MODEL_16GB_OR_LESS = "qwen3:4b"


@lru_cache(maxsize=1)
def get_app_data_dir() -> Path:
    local_app_data = os.environ.get("LOCALAPPDATA")
    base = Path(local_app_data) if local_app_data else (Path.home() / "AppData" / "Local")
    app_dir = base / "NLSAA"
    app_dir.mkdir(parents=True, exist_ok=True)
    return app_dir


def get_workspace_dir() -> Path:
    ws_dir = get_app_data_dir() / "workspace"
    ws_dir.mkdir(parents=True, exist_ok=True)
    return ws_dir


def get_session_db_path() -> Path:
    return get_workspace_dir() / "active_data.sqlite"


def get_config_path() -> Path:
    return get_app_data_dir() / "config.json"


def get_heartbeat_path() -> Path:
    return get_app_data_dir() / "heartbeat.json"


def load_app_config() -> dict:
    cfg_path = get_config_path()
    default_cfg = {
        "ram_tier": "over_16gb",
        "model_name": DEFAULT_MODEL_OVER_16GB,
    }
    if not cfg_path.exists():
        return default_cfg
    try:
        data = json.loads(cfg_path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            merged = dict(default_cfg)
            merged.update(data)
            return merged
    except Exception:
        pass
    return default_cfg


def save_app_config(config: dict) -> None:
    cfg_path = get_config_path()
    cfg_path.write_text(json.dumps(config, indent=2), encoding="utf-8")
