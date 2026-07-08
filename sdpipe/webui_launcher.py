"""Stable Diffusion WebUI プロセスの起動と起動確認。"""
from __future__ import annotations

import asyncio
import os
import subprocess
import time
from pathlib import Path

from sdpipe.sd_client import SDWebUIClient

# モデル読み込みを含めた起動待ちの上限
STARTUP_TIMEOUT_SEC = 300
POLL_INTERVAL_SEC = 5


class WebUILaunchError(Exception):
    """起動に失敗したときに送出。メッセージはそのままDiscordに返す。"""


class WebUILauncher:
    def __init__(self, command: str, sd_client: SDWebUIClient):
        self._command = command
        self._sd_client = sd_client
        self._process: subprocess.Popen | None = None
        self._starting = False

    @property
    def is_starting(self) -> bool:
        return self._starting

    async def start(self) -> float:
        """WebUIを起動し、APIの応答を確認できるまで待つ。所要秒数を返す。"""
        if self._starting:
            raise WebUILaunchError("既に起動処理中です。")
        self._starting = True
        try:
            self._spawn()
            return await self._wait_until_alive()
        finally:
            self._starting = False

    def _spawn(self) -> None:
        command_path = Path(self._command)
        if not command_path.exists():
            raise WebUILaunchError(
                f"起動コマンドが見つかりません: {self._command} "
                "(.env の WEBUI_COMMAND を確認してください)"
            )
        cwd = str(command_path.parent)
        try:
            if os.name == "nt":
                # 別コンソールで起動し、WebUI自体のログはそちらに出す
                self._process = subprocess.Popen(
                    ["cmd", "/c", str(command_path)],
                    cwd=cwd,
                    creationflags=subprocess.CREATE_NEW_CONSOLE,
                )
            else:
                self._process = subprocess.Popen(
                    ["/bin/sh", str(command_path)],
                    cwd=cwd,
                )
        except OSError as e:
            raise WebUILaunchError(f"プロセスを起動できません: {e}") from e

    async def _wait_until_alive(self) -> float:
        started = time.monotonic()
        while True:
            await asyncio.sleep(POLL_INTERVAL_SEC)
            if await self._sd_client.is_alive():
                return time.monotonic() - started
            if self._process is not None and self._process.poll() is not None:
                raise WebUILaunchError(
                    f"WebUI プロセスが起動途中で終了しました "
                    f"(exit code {self._process.returncode})。"
                    "WebUI側のコンソールログを確認してください。"
                )
            if time.monotonic() - started > STARTUP_TIMEOUT_SEC:
                raise WebUILaunchError(
                    f"{STARTUP_TIMEOUT_SEC}秒以内に起動を確認できませんでした。"
                )
