"""Application settings and path helpers."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="OPENFLASH_",
        env_file=".env",
        extra="ignore",
    )

    app_name: str = "OpenFlash"
    host: str = "0.0.0.0"
    port: int = 8080
    debug: bool = False

    # Gate the whole UI / API with a password-only login page.
    # Empty locally by default; Render sets OPENFLASH_ACCESS_PASSWORD=1041.
    access_password: str = ""

    # Safety — hard defaults; cannot be overridden to enable TX via env alone
    allow_vehicle_tx: bool = False
    require_bench_isolation: bool = True
    default_mode: Literal["read_only", "simulation", "bench"] = "read_only"

    data_dir: Path = ROOT / "data"
    config_dir: Path = ROOT / "config"
    profiles_dir: Path = ROOT / "config" / "profiles"
    recordings_dir: Path = ROOT / "data" / "recordings"
    exports_dir: Path = ROOT / "data" / "exports"
    db_path: Path = ROOT / "data" / "openflash.db"

    default_baud: int = 38400
    monitor_buffer_size: int = 5000
    ws_broadcast_hz: float = 10.0

    elm_timeout_s: float = 2.0
    elm_probe_timeout_s: float = 1.5


settings = Settings()


def ensure_directories() -> None:
    for path in (
        settings.data_dir,
        settings.profiles_dir,
        settings.recordings_dir,
        settings.exports_dir,
        settings.config_dir,
        ROOT / "logs",
    ):
        path.mkdir(parents=True, exist_ok=True)
