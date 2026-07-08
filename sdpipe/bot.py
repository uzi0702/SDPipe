"""Discord Bot 本体。コマンドの受付と応答のみを担当する。"""
from __future__ import annotations

import asyncio
import logging
import time

import discord
from discord import app_commands
from discord.ext import commands

from sdpipe.config import Config
from sdpipe.image_store import ImageStore
from sdpipe.parser import PromptParser, ValidationError
from sdpipe.sd_client import SDWebUIClient, SDWebUIError
from sdpipe.webui_launcher import WebUILauncher, WebUILaunchError

log = logging.getLogger(__name__)


class SDPipeBot(commands.Bot):
    def __init__(self, config: Config):
        intents = discord.Intents.default()
        # !a などのプレフィックスコマンドに必要 (Developer Portal で
        # Message Content Intent を有効にすること)
        intents.message_content = True
        super().__init__(command_prefix="!", intents=intents)
        self.config = config
        self.sd_client = SDWebUIClient(config.sd_api_url)
        self.image_store = ImageStore(config.output_dir)
        self.prompt_parser = PromptParser(config)
        self.webui_launcher = WebUILauncher(config.webui_command, self.sd_client)
        # GPUを守るため生成は常に1件ずつ実行する
        self._gen_lock = asyncio.Lock()

    async def setup_hook(self) -> None:
        self._register_commands()
        if self.config.guild_id is not None:
            guild = discord.Object(id=self.config.guild_id)
            self.tree.copy_global_to(guild=guild)
            await self.tree.sync(guild=guild)
            log.info("スラッシュコマンドをギルド %s に同期しました", self.config.guild_id)
        else:
            await self.tree.sync()
            log.info("スラッシュコマンドをグローバルに同期しました (反映まで最大1時間)")

    async def on_ready(self) -> None:
        log.info("ログイン完了: %s (id=%s)", self.user, self.user.id)

    def _register_commands(self) -> None:
        @self.tree.command(name="gen", description="Stable Diffusion で画像を生成する")
        @app_commands.describe(
            prompt="生成プロンプト",
            negative="ネガティブプロンプト",
            width="幅 (8の倍数, 256〜1216)",
            height="高さ (8の倍数, 256〜1216)",
            steps="サンプリングステップ数 (1〜100)",
            cfg="CFGスケール (1〜30)",
            seed="シード値 (-1でランダム)",
            count="生成枚数 (1〜4)",
        )
        async def cmd_generate(
            interaction: discord.Interaction,
            prompt: str,
            negative: str | None = None,
            width: int | None = None,
            height: int | None = None,
            steps: int | None = None,
            cfg: float | None = None,
            seed: int | None = None,
            count: int | None = None,
        ) -> None:
            await self._handle_generate(
                interaction, prompt, negative, width, height, steps, cfg, seed, count
            )

        @self.tree.command(name="status", description="Stable Diffusion WebUI の状態を確認する")
        async def cmd_status(interaction: discord.Interaction) -> None:
            await self._handle_status(interaction)

        @self.tree.command(name="start", description="Stable Diffusion WebUI を起動する")
        async def cmd_start_webui(interaction: discord.Interaction) -> None:
            # 起動確認まで数分かかりうるので defer する
            await interaction.response.defer(thinking=True)
            await self._handle_start_webui(interaction.followup.send)

        @self.command(name="a", help="Stable Diffusion WebUI を起動する")
        async def cmd_start_webui_prefix(ctx: commands.Context) -> None:
            await self._handle_start_webui(ctx.send)

    async def on_command_error(
        self, ctx: commands.Context, error: commands.CommandError
    ) -> None:
        if isinstance(error, commands.CommandNotFound):
            return  # !a 以外の ! 始まりメッセージは無視
        log.error("コマンドエラー: %s", error)

    async def _handle_start_webui(self, send) -> None:
        """WebUI を起動し、API応答を確認できたら Discord に報告する。

        send: ctx.send / interaction.followup.send のどちらでも渡せる。
        """
        if await self.sd_client.is_alive():
            await send("🟢 WebUI は既に起動しています。`/gen` で生成できます。")
            return
        if self.webui_launcher.is_starting:
            await send("⏳ WebUI は起動処理中です。完了までお待ちください。")
            return

        await send("🚀 WebUI を起動しています… (モデル読み込みを含め数十秒〜数分かかります)")
        try:
            elapsed = await self.webui_launcher.start()
        except WebUILaunchError as e:
            await send(f"❌ WebUI の起動に失敗しました: {e}")
            return

        await send(f"✅ WebUI の起動を確認しました ({elapsed:.0f}秒)。`/gen` で生成できます。")

    async def _handle_generate(
        self,
        interaction: discord.Interaction,
        prompt: str,
        negative: str | None,
        width: int | None,
        height: int | None,
        steps: int | None,
        cfg: float | None,
        seed: int | None,
        count: int | None,
    ) -> None:
        try:
            request = self.prompt_parser.parse(
                prompt=prompt,
                negative_prompt=negative,
                width=width,
                height=height,
                steps=steps,
                cfg_scale=cfg,
                seed=seed,
                batch_size=count,
            )
        except ValidationError as e:
            await interaction.response.send_message(f"⚠️ {e}", ephemeral=True)
            return

        # 生成は数十秒〜数分かかるので、3秒制限のある通常応答ではなくdeferする
        await interaction.response.defer(thinking=True)

        if self._gen_lock.locked():
            await interaction.followup.send("⏳ 先行の生成が実行中です。順番待ちに入ります…")

        async with self._gen_lock:
            if not await self.sd_client.is_alive():
                await interaction.followup.send(
                    f"❌ WebUI に接続できません ({self.config.sd_api_url})。"
                    "`!a` または `/start` で起動してください。"
                )
                return

            await interaction.followup.send(
                f"🎨 生成開始: {request.width}x{request.height} / "
                f"steps={request.steps} / {request.batch_size}枚"
            )

            started = time.monotonic()
            try:
                images, actual_seed = await self.sd_client.txt2img(request)
            except SDWebUIError as e:
                await interaction.followup.send(f"❌ 生成に失敗しました: {e}")
                return
            elapsed = time.monotonic() - started

            result = self.image_store.save(images, request, actual_seed, elapsed)

        # 画像は添付しない (仕様)。完了テキストのみ返す
        await interaction.followup.send(result.summary())

    async def _handle_status(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(thinking=True, ephemeral=True)
        alive = await self.sd_client.is_alive()
        busy = self._gen_lock.locked()
        if alive:
            webui_state = "🟢 稼働中"
        elif self.webui_launcher.is_starting:
            webui_state = "🟡 起動処理中"
        else:
            webui_state = "🔴 停止中 (`!a` または `/start` で起動)"
        lines = [
            f"WebUI ({self.config.sd_api_url}): {webui_state}",
            f"生成キュー: {'⏳ 実行中' if busy else '💤 待機中'}",
            f"保存先: `{self.config.output_dir}`",
        ]
        await interaction.followup.send("\n".join(lines), ephemeral=True)
