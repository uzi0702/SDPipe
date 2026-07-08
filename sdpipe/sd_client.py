"""AUTOMATIC1111 Stable Diffusion WebUI の REST API ラッパー。"""
from __future__ import annotations

import base64
import json

import aiohttp

from sdpipe.parser import GenerationRequest

# 高解像度・多枚数でも生成が終わるよう長めに取る
GENERATION_TIMEOUT_SEC = 600


class SDWebUIError(Exception):
    """WebUI との通信に失敗したときに送出。"""


class SDWebUIClient:
    def __init__(self, api_url: str):
        self._api_url = api_url.rstrip("/")

    async def is_alive(self) -> bool:
        try:
            timeout = aiohttp.ClientTimeout(total=5)
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.get(f"{self._api_url}/sdapi/v1/options") as resp:
                    return resp.status == 200
        except aiohttp.ClientError:
            return False
        except TimeoutError:
            return False

    async def txt2img(self, request: GenerationRequest) -> tuple[list[bytes], int]:
        """画像を生成し、(PNGバイト列のリスト, 実際に使われたseed) を返す。"""
        timeout = aiohttp.ClientTimeout(total=GENERATION_TIMEOUT_SEC)
        try:
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.post(
                    f"{self._api_url}/sdapi/v1/txt2img",
                    json=request.to_payload(),
                ) as resp:
                    if resp.status != 200:
                        body = await resp.text()
                        raise SDWebUIError(
                            f"WebUI がエラーを返しました (HTTP {resp.status}): {body[:200]}"
                        )
                    data = await resp.json()
        except aiohttp.ClientError as e:
            raise SDWebUIError(f"WebUI に接続できません: {e}") from e
        except TimeoutError as e:
            raise SDWebUIError(
                f"生成がタイムアウトしました ({GENERATION_TIMEOUT_SEC}秒)"
            ) from e

        images = [base64.b64decode(b64) for b64 in data.get("images", [])]
        if not images:
            raise SDWebUIError("WebUI から画像が返されませんでした。")

        # seed=-1 (ランダム) の場合、実際のseedはレスポンスのinfoに入っている
        seed = request.seed
        try:
            info = json.loads(data.get("info", "{}"))
            seed = int(info.get("seed", seed))
        except (ValueError, TypeError):
            pass

        return images, seed
