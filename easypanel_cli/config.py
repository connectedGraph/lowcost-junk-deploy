"""Profile storage for easypanel-cli.

Config lives in ~/.config/easypanel-cli/config.json with mode 0600.
The panel password is stored in plain text (the panel itself has no token API);
prefer passing it through an environment variable if you do not want it on disk.
"""

from __future__ import annotations

import json
import os
import pathlib
import stat


CONFIG_DIR = pathlib.Path(
    os.environ.get("EASYPANEL_CLI_CONFIG", "~/.config/easypanel-cli")
).expanduser()
CONFIG_FILE = CONFIG_DIR / "config.json"


def load() -> dict:
    if not CONFIG_FILE.exists():
        return {"default": None, "profiles": {}}
    with CONFIG_FILE.open(encoding="utf-8") as fh:
        data = json.load(fh)
    data.setdefault("default", None)
    data.setdefault("profiles", {})
    return data


def save(data: dict) -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    tmp = CONFIG_FILE.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, ensure_ascii=False)
    os.chmod(tmp, stat.S_IRUSR | stat.S_IWUSR)
    tmp.replace(CONFIG_FILE)


def add_profile(name: str, profile: dict) -> None:
    data = load()
    data["profiles"][name] = profile
    if not data.get("default"):
        data["default"] = name
    save(data)


def get_profile(name: str | None = None) -> tuple[str, dict]:
    data = load()
    name = name or os.environ.get("EP_PROFILE") or data.get("default")
    if not name:
        raise SystemExit("no profile configured; run: epanel config add <name> --url ... --user ...")
    if name not in data["profiles"]:
        raise SystemExit(f"unknown profile: {name}")
    return name, data["profiles"][name]


def set_default(name: str) -> None:
    data = load()
    if name not in data["profiles"]:
        raise SystemExit(f"unknown profile: {name}")
    data["default"] = name
    save(data)


def remove_profile(name: str) -> None:
    data = load()
    data["profiles"].pop(name, None)
    if data.get("default") == name:
        data["default"] = next(iter(data["profiles"]), None)
    save(data)


def secret(profile: dict, flag_password: str | None = None) -> str:
    """Resolve the password: CLI flag > env EP_PASSWORD > profile > prompt."""
    if flag_password is not None:
        return flag_password
    env = os.environ.get("EP_PASSWORD")
    if env:
        return env
    if profile.get("password"):
        return profile["password"]
    import getpass

    return getpass.getpass("panel password: ")
