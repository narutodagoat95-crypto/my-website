"""Image enhancement engine.

Primary backend: the official Real-ESRGAN ncnn-vulkan executable (fast on
NVIDIA/AMD/Intel GPUs). Fallbacks: the same network in PyTorch, then a classic
Lanczos + unsharp pass. Everything runs locally; images never leave the machine.
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import threading
import urllib.request
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageFilter

ROOT = Path(__file__).resolve().parent
ENGINE_DIR = ROOT / "engine"
NCNN_NAME = "realesrgan-ncnn-vulkan.exe" if sys.platform.startswith("win") else "realesrgan-ncnn-vulkan"
NCNN_PATH = ENGINE_DIR / NCNN_NAME

MODELS_DIR = ROOT / "models"
MODEL_FILE = "RealESRGAN_x4plus.pth"
MODEL_URL = (
    "https://github.com/xinntao/Real-ESRGAN/releases/download/"
    "v0.1.0/RealESRGAN_x4plus.pth"
)
MODEL_MIN_BYTES = 60_000_000


class EnhancementError(RuntimeError):
    """Raised when an image cannot be enhanced."""


def _download_model(destination: Path) -> None:
    """Download the official PyTorch weights once, atomically."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists() and destination.stat().st_size > MODEL_MIN_BYTES:
        return

    partial = destination.with_suffix(".pth.part")
    print("[upscaler] Downloading PyTorch model (~64 MB) ...", flush=True)
    request = urllib.request.Request(
        MODEL_URL, headers={"User-Agent": "Mozilla/5.0 (image-upscaler)"}
    )
    with urllib.request.urlopen(request, timeout=120) as response, open(partial, "wb") as handle:
        while True:
            chunk = response.read(1024 * 1024)
            if not chunk:
                break
            handle.write(chunk)
    if partial.stat().st_size < MODEL_MIN_BYTES:
        partial.unlink(missing_ok=True)
        raise EnhancementError("Downloaded model file was incomplete.")
    partial.replace(destination)
    print("[upscaler] Model ready.", flush=True)


class Upscaler:
    def __init__(self, tile: int = 400, tile_pad: int = 16) -> None:
        self.tile = tile
        self.tile_pad = tile_pad
        self.backend = "loading"
        self.device = "cpu"
        self.error: str | None = None
        self.warning: str | None = None
        self._ready = threading.Event()
        self._lock = threading.Lock()
        self._ncnn: Path | None = NCNN_PATH if NCNN_PATH.exists() else None
        self._torch: Any = None
        self._model: Any = None
        threading.Thread(target=self._initialize, daemon=True).start()

    # ------------------------------------------------------------------ init
    def _initialize(self) -> None:
        if self._ncnn is not None:
            try:
                self._enhance_ncnn(np.zeros((8, 8, 3), dtype=np.uint8), 4)
                self.backend = "ai-ncnn"
                self.device = "vulkan"
                print("[upscaler] Real-ESRGAN ncnn engine ready (GPU).", flush=True)
            except Exception as exc:  # noqa: BLE001
                self.error = f"ncnn engine: {type(exc).__name__}: {exc}"
                self._ncnn = None
                print(f"[upscaler] ncnn engine unavailable: {self.error}", flush=True)
        if self._ncnn is None:
            self._initialize_torch()
        self._ready.set()

    def _initialize_torch(self) -> None:
        try:
            import torch

            self._torch = torch
            self.device = "cuda" if torch.cuda.is_available() else "cpu"
            _download_model(MODELS_DIR / MODEL_FILE)

            from rrdbnet import RRDBNet

            checkpoint = torch.load(
                MODELS_DIR / MODEL_FILE, map_location="cpu", weights_only=True
            )
            params = checkpoint.get("params_ema") or checkpoint.get("params")
            model = RRDBNet(3, 3, 4, 64, 23, 32)
            model.load_state_dict(params if params is not None else checkpoint, strict=True)
            model.eval()
            if self.device == "cuda":
                model = model.half().cuda().to(memory_format=torch.channels_last)
            else:
                model = model.to(memory_format=torch.channels_last)  # ~30% faster on CPU
            self._model = model
            self.backend = "ai"
            self.error = None
            print(f"[upscaler] PyTorch Real-ESRGAN ready on {self.device}.", flush=True)
        except Exception as exc:  # noqa: BLE001 - fallback must never crash the app
            self.backend = "classic"
            self.error = f"{type(exc).__name__}: {exc}"
            print(f"[upscaler] AI unavailable, using classic mode: {self.error}", flush=True)

    def wait_until_ready(self, timeout: float = 600.0) -> None:
        if not self._ready.wait(timeout):
            raise EnhancementError("The enhancement engine is still starting up.")

    def status(self) -> dict[str, Any]:
        ready = self._ready.is_set()
        state = "loading" if not ready else (
            "ready" if self.backend in ("ai-ncnn", "ai") else "classic"
        )
        return {
            "state": state,
            "backend": self.backend if ready else "loading",
            "device": self.device,
            "error": self.error,
            "warning": self.warning,
            "model": "RealESRGAN_x4plus" if state == "ready" else None,
        }

    # ------------------------------------------------------------- ncnn path
    def _enhance_ncnn(
        self, bgr: np.ndarray, scale: int, force_tiled: bool = False
    ) -> np.ndarray:
        """Run the bundled official binary. Returns RGB uint8 at 4x."""
        assert self._ncnn is not None
        # No tiling is roughly 2x faster on the GPU, but very large images can
        # exhaust VRAM, so switch to tiled mode above a safe threshold.
        tile = 400 if force_tiled or max(bgr.shape[:2]) > 1600 else 0
        with tempfile.TemporaryDirectory(prefix="pixellift-") as tmp:
            source = Path(tmp) / "input.png"
            target = Path(tmp) / "output.png"
            if not cv2.imwrite(str(source), bgr):
                raise EnhancementError("Could not stage the image for enhancement.")
            command = [
                str(self._ncnn),
                "-i", str(source),
                "-o", str(target),
                "-n", "realesrgan-x4plus",
                "-s", "4",
                "-t", str(tile),
                "-f", "png",
            ]
            try:
                proc = subprocess.run(
                    command,
                    cwd=str(ENGINE_DIR),
                    capture_output=True,
                    text=True,
                    timeout=300,
                )
            except subprocess.TimeoutExpired as exc:
                raise EnhancementError("Enhancement timed out. Try a smaller image.") from exc
            if proc.returncode != 0 or not target.exists():
                detail = (proc.stderr or proc.stdout or "").strip()[-300:]
                raise EnhancementError(f"AI engine failed: {detail or 'unknown error'}")
            result = cv2.imread(str(target), cv2.IMREAD_COLOR)
            if result is None:
                raise EnhancementError("AI engine produced an unreadable image.")
        return cv2.cvtColor(result, cv2.COLOR_BGR2RGB)

    # ------------------------------------------------------------ torch path
    def _run_model(self, tensor: Any) -> Any:
        torch = self._torch
        scale = 4
        b, c, h, w = tensor.shape
        if self.tile <= 0 or (h <= self.tile and w <= self.tile):
            with torch.inference_mode():
                return self._model(tensor)

        pad = self.tile_pad
        output = torch.zeros(
            (b, c, h * scale, w * scale), dtype=tensor.dtype, device=tensor.device
        )
        for y in range(0, h, self.tile):
            for x in range(0, w, self.tile):
                y0, y1 = max(0, y - pad), min(h, y + self.tile + pad)
                x0, x1 = max(0, x - pad), min(w, x + self.tile + pad)
                patch = tensor[:, :, y0:y1, x0:x1]
                ph, pw = patch.shape[2], patch.shape[3]
                pad_bottom = (4 - ph % 4) % 4
                pad_right = (4 - pw % 4) % 4
                if pad_bottom or pad_right:
                    patch = torch.nn.functional.pad(
                        patch, (0, pad_right, 0, pad_bottom), mode="reflect"
                    )
                with torch.inference_mode():
                    prediction = self._model(patch)
                prediction = prediction[:, :, : ph * scale, : pw * scale]

                cy0 = 0 if y == 0 else pad
                cx0 = 0 if x == 0 else pad
                cy1 = self.tile if y + self.tile < h else h - y + pad
                cx1 = self.tile if x + self.tile < w else w - x + pad
                output[
                    :, :,
                    y * scale : y * scale + (cy1 - cy0) * scale,
                    x * scale : x * scale + (cx1 - cx0) * scale,
                ] = prediction[
                    :, :,
                    cy0 * scale : cy1 * scale,
                    cx0 * scale : cx1 * scale,
                ]
        return output

    def _enhance_torch(self, bgr: np.ndarray) -> np.ndarray:
        torch = self._torch
        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        tensor = (
            torch.from_numpy(np.ascontiguousarray(rgb))
            .float()
            .div_(255.0)
            .permute(2, 0, 1)
            .unsqueeze(0)
            .contiguous(memory_format=torch.channels_last)
        )
        if self.device == "cuda":
            tensor = tensor.half().cuda()
        with self._lock:
            result = self._run_model(tensor)
            return (
                result.squeeze(0)
                .permute(1, 2, 0)
                .float()
                .clamp(0, 1)
                .mul(255)
                .round()
                .cpu()
                .contiguous()
                .numpy()
                .astype(np.uint8)
            )

    # --------------------------------------------------------------- enhance
    def enhance(
        self,
        image: Image.Image,
        scale: int = 4,
        denoise: float = 0.0,
        sharpness: float = 0.6,
    ) -> Image.Image:
        """Return an enhanced copy of *image* at ``scale`` times its size."""
        self.wait_until_ready()
        if scale not in (2, 4):
            raise EnhancementError("Scale must be 2 or 4.")
        denoise = min(1.0, max(0.0, float(denoise)))
        sharpness = min(2.0, max(0.0, float(sharpness)))
        self.warning = None

        source = image.convert("RGB")
        bgr = cv2.cvtColor(np.asarray(source), cv2.COLOR_RGB2BGR)

        if denoise > 0:
            strength = 3.0 + denoise * 17.0
            bgr = cv2.fastNlMeansDenoisingColored(bgr, None, strength, strength, 7, 21)

        if self.backend == "ai-ncnn" and self._ncnn is not None:
            try:
                result = self._enhance_ncnn(bgr, scale)
            except EnhancementError:
                try:  # retry tiled in case the untitled pass ran out of VRAM
                    result = self._enhance_ncnn(bgr, scale, force_tiled=True)
                except EnhancementError as exc:
                    self.warning = f"GPU engine failed ({exc}); used a fallback."
                    if self._model is None:
                        self._initialize_torch()
                    if self._model is not None and self.backend == "ai":
                        result = self._enhance_torch(bgr)
                    else:
                        result = self._classic(bgr)
        elif self.backend == "ai" and self._model is not None:
            result = self._enhance_torch(bgr)
        else:
            result = self._classic(bgr)

        return self._finish(result, scale, sharpness)

    def _finish(self, result: np.ndarray, scale: int, sharpness: float) -> Image.Image:
        if scale == 2:
            height, width = result.shape[:2]
            result = cv2.resize(
                result, (width // 2, height // 2), interpolation=cv2.INTER_AREA
            )
        enhanced = Image.fromarray(result)
        if sharpness > 0:
            enhanced = enhanced.filter(
                ImageFilter.UnsharpMask(
                    radius=2, percent=int(sharpness * 160), threshold=2
                )
            )
        return enhanced

    @staticmethod
    def _classic(bgr: np.ndarray) -> np.ndarray:
        height, width = bgr.shape[:2]
        enlarged = cv2.resize(
            bgr, (width * 4, height * 4), interpolation=cv2.INTER_LANCZOS4
        )
        return cv2.cvtColor(enlarged, cv2.COLOR_BGR2RGB)

    # ------------------------------------------------------------- batch mode
    def enhance_many(
        self,
        images: list[Image.Image],
        scale: int = 4,
        denoise: float = 0.0,
        sharpness: float = 0.6,
    ) -> list[Image.Image]:
        """Enhance a batch. The ncnn engine processes all images in one launch,
        which avoids paying the ~2s process/model startup for every image."""
        self.wait_until_ready()
        if scale not in (2, 4):
            raise EnhancementError("Scale must be 2 or 4.")
        self.warning = None
        if self.backend == "ai-ncnn" and self._ncnn is not None and len(images) > 1:
            try:
                return self._enhance_ncnn_many(images, scale, denoise, sharpness)
            except EnhancementError as exc:
                self.warning = f"Batch GPU pass failed ({exc}); used single-image mode."
        return [self.enhance(image, scale, denoise, sharpness) for image in images]

    def _enhance_ncnn_many(
        self,
        images: list[Image.Image],
        scale: int,
        denoise: float,
        sharpness: float,
    ) -> list[Image.Image]:
        assert self._ncnn is not None
        with tempfile.TemporaryDirectory(prefix="pixellift-batch-") as tmp:
            source_dir = Path(tmp) / "in"
            output_dir = Path(tmp) / "out"
            source_dir.mkdir()
            output_dir.mkdir()

            largest = 0
            for index, image in enumerate(images):
                bgr = cv2.cvtColor(np.asarray(image.convert("RGB")), cv2.COLOR_RGB2BGR)
                if denoise > 0:
                    strength = 3.0 + min(1.0, max(0.0, denoise)) * 17.0
                    bgr = cv2.fastNlMeansDenoisingColored(
                        bgr, None, strength, strength, 7, 21
                    )
                largest = max(largest, bgr.shape[0], bgr.shape[1])
                if not cv2.imwrite(str(source_dir / f"{index:04d}.png"), bgr):
                    raise EnhancementError("Could not stage a batch image.")

            tile = 400 if largest > 1600 else 0
            command = [
                str(self._ncnn),
                "-i", str(source_dir) + os.sep,
                "-o", str(output_dir) + os.sep,
                "-n", "realesrgan-x4plus",
                "-s", "4",
                "-t", str(tile),
                "-f", "png",
            ]
            try:
                proc = subprocess.run(
                    command,
                    cwd=str(ENGINE_DIR),
                    capture_output=True,
                    text=True,
                    timeout=900,
                )
            except subprocess.TimeoutExpired as exc:
                raise EnhancementError("Batch enhancement timed out.") from exc
            if proc.returncode != 0:
                detail = (proc.stderr or proc.stdout or "").strip()[-300:]
                raise EnhancementError(f"Batch GPU engine failed: {detail or 'unknown error'}")

            outputs = sorted(output_dir.glob("*.png"))
            if len(outputs) != len(images):
                raise EnhancementError(
                    f"Expected {len(images)} enhanced images, got {len(outputs)}."
                )
            results = []
            for path in outputs:
                bgr = cv2.imread(str(path), cv2.IMREAD_COLOR)
                if bgr is None:
                    raise EnhancementError("A batch result could not be read.")
                rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
                results.append(self._finish(rgb, scale, sharpness))
            return results


upscaler = Upscaler()


def to_png_bytes(image: Image.Image) -> bytes:
    import io

    buffer = io.BytesIO()
    image.save(buffer, format="PNG", optimize=True)
    return buffer.getvalue()
