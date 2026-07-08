"""設定の読み込み。.env またはOS環境変数から取得する。"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


@dataclass(frozen=True)
class Config:
    discord_token: str
    sd_api_url: str
    output_dir: Path
    webui_command: str
    guild_id: int | None
    default_width: int
    default_height: int
    default_steps: int

    @classmethod
    def load(cls) -> "Config":
        load_dotenv()

        token = os.environ.get("DISCORD_TOKEN", "").strip()
        if not token or token == "your-bot-token-here":
            raise RuntimeError(
                "DISCORD_TOKEN が設定されていません。"
                ".env.example をコピーして .env を作成してください。"
            )

        guild_id_raw = os.environ.get("DISCORD_GUILD_ID", "").strip()

        return cls(
            discord_token=token,
            sd_api_url=os.environ.get("SD_API_URL", "http://127.0.0.1:7860"),
            output_dir=Path(os.environ.get("OUTPUT_DIR", "./output")),
            webui_command=os.environ.get(
                "WEBUI_COMMAND", "C:/stable-diffusion-webui/webui-user.bat"
            ),
            guild_id=int(guild_id_raw) if guild_id_raw else None,
            default_width=int(os.environ.get("DEFAULT_WIDTH", "512")),
            default_height=int(os.environ.get("DEFAULT_HEIGHT", "512")),
            default_steps=int(os.environ.get("DEFAULT_STEPS", "20")),
        )
