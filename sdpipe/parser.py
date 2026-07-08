"""コマンド引数の検証と GenerationRequest への変換。"""
from __future__ import annotations

from dataclasses import dataclass

from sdpipe.config import Config

# VRAM保護のための上限
MIN_SIZE = 256
MAX_SIZE = 1216
MAX_STEPS = 100
MIN_CFG = 1.0
MAX_CFG = 30.0
MAX_BATCH = 4


class ValidationError(Exception):
    """パラメータが不正なときに送出。メッセージはそのままDiscordに返す。"""


@dataclass(frozen=True)
class GenerationRequest:
    prompt: str
    negative_prompt: str
    width: int
    height: int
    steps: int
    cfg_scale: float
    seed: int
    batch_size: int

    def to_payload(self) -> dict:
        """AUTOMATIC1111 WebUI /sdapi/v1/txt2img のペイロード形式に変換する。"""
        return {
            "prompt": self.prompt,
            "negative_prompt": self.negative_prompt,
            "width": self.width,
            "height": self.height,
            "steps": self.steps,
            "cfg_scale": self.cfg_scale,
            "seed": self.seed,
            "batch_size": self.batch_size,
        }


class PromptParser:
    def __init__(self, config: Config):
        self._config = config

    def parse(
        self,
        prompt: str,
        negative_prompt: str | None = None,
        width: int | None = None,
        height: int | None = None,
        steps: int | None = None,
        cfg_scale: float | None = None,
        seed: int | None = None,
        batch_size: int | None = None,
    ) -> GenerationRequest:
        prompt = prompt.strip()
        if not prompt:
            raise ValidationError("プロンプトが空です。")

        width = width if width is not None else self._config.default_width
        height = height if height is not None else self._config.default_height
        steps = steps if steps is not None else self._config.default_steps
        cfg_scale = cfg_scale if cfg_scale is not None else 7.0
        seed = seed if seed is not None else -1
        batch_size = batch_size if batch_size is not None else 1

        self._validate_size(width, height)

        if not (1 <= steps <= MAX_STEPS):
            raise ValidationError(f"steps は 1〜{MAX_STEPS} で指定してください。")
        if not (MIN_CFG <= cfg_scale <= MAX_CFG):
            raise ValidationError(f"cfg_scale は {MIN_CFG}〜{MAX_CFG} で指定してください。")
        if not (1 <= batch_size <= MAX_BATCH):
            raise ValidationError(f"枚数は 1〜{MAX_BATCH} で指定してください。")
        if seed < -1:
            raise ValidationError("seed は -1 (ランダム) 以上で指定してください。")

        return GenerationRequest(
            prompt=prompt,
            negative_prompt=(negative_prompt or "").strip(),
            width=width,
            height=height,
            steps=steps,
            cfg_scale=cfg_scale,
            seed=seed,
            batch_size=batch_size,
        )

    def _validate_size(self, width: int, height: int) -> None:
        for name, value in (("width", width), ("height", height)):
            if not (MIN_SIZE <= value <= MAX_SIZE):
                raise ValidationError(
                    f"{name} は {MIN_SIZE}〜{MAX_SIZE} で指定してください。"
                )
            if value % 8 != 0:
                raise ValidationError(f"{name} は 8 の倍数で指定してください。")
