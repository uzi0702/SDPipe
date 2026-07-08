"""生成画像とメタデータのSSDへの保存。保存先はImmichの外部ライブラリと同一パス。"""
from __future__ import annotations

import json
from dataclasses import dataclass, asdict
from datetime import datetime
from pathlib import Path

from sdpipe.parser import GenerationRequest


@dataclass(frozen=True)
class GenerationResult:
    saved_paths: list[Path]
    seed: int
    elapsed_sec: float

    def summary(self) -> str:
        return (
            f"✅ 生成完了: {len(self.saved_paths)}枚 / "
            f"seed={self.seed} / {self.elapsed_sec:.1f}秒\n"
            f"保存先: `{self.saved_paths[0].parent}` (Immichで閲覧できます)"
        )


class ImageStore:
    def __init__(self, output_dir: Path):
        self._output_dir = output_dir
        self._output_dir.mkdir(parents=True, exist_ok=True)

    def save(
        self,
        images: list[bytes],
        request: GenerationRequest,
        seed: int,
        elapsed_sec: float,
    ) -> GenerationResult:
        base = self._build_filename(seed)
        paths: list[Path] = []

        for i, image in enumerate(images):
            suffix = f"_{i:02d}" if len(images) > 1 else ""
            path = self._output_dir / f"{base}{suffix}.png"
            path.write_bytes(image)
            paths.append(path)

        self._write_metadata(request, seed, self._output_dir / f"{base}.json")

        return GenerationResult(saved_paths=paths, seed=seed, elapsed_sec=elapsed_sec)

    def _build_filename(self, seed: int) -> str:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return f"{timestamp}_{seed}"

    def _write_metadata(
        self, request: GenerationRequest, seed: int, path: Path
    ) -> None:
        """再現用に生成パラメータをJSONで残す。"""
        meta = asdict(request)
        meta["seed"] = seed
        path.write_text(
            json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
        )
