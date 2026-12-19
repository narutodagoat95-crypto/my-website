"""Fast, local background removal.

Uses the tiny ``u2netp`` segmentation model through OpenCV's built-in DNN
engine, so no extra Python packages are needed. The model (~4.6 MB) is cached
in ``models/bgremove`` and downloaded once if missing. Every result is also
saved automatically as a transparent PNG into an output folder.
"""
from __future__ import annotations

import os
import threading
import urllib.request
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent
MODEL_DIR = ROOT / "models" / "bgremove"
MODEL_FILE = "u2netp.onnx"
MODEL_PATH = MODEL_DIR / MODEL_FILE
MODEL_URL = "https://github.com/danielgatis/rembg/releases/download/v0.0.0/u2netp.onnx"
MODEL_MIN_BYTES = 4_000_000

INPUT_SIZE = 320
MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)

DEFAULT_OUTPUT_DIR = Path.home() / "Desktop" / "Background Removed"


class BackgroundRemovalError(RuntimeError):
    """Raised when the background cannot be removed."""


def _ensure_model() -> None:
    """Make sure the small ONNX model is present, downloading it once."""
    if MODEL_PATH.exists() and MODEL_PATH.stat().st_size > MODEL_MIN_BYTES:
        return
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    partial = MODEL_PATH.with_suffix(".onnx.part")
    print("[bgremove] Downloading u2netp model (~4.6 MB) ...", flush=True)
    request = urllib.request.Request(
        MODEL_URL, headers={"User-Agent": "Mozilla/5.0 (background-remover)"}
    )
    with urllib.request.urlopen(request, timeout=120) as response, open(partial, "wb") as handle:
        while True:
            chunk = response.read(256 * 1024)
            if not chunk:
                break
            handle.write(chunk)
    if partial.stat().st_size < MODEL_MIN_BYTES:
        partial.unlink(missing_ok=True)
        raise BackgroundRemovalError("Downloaded model file was incomplete.")
    partial.replace(MODEL_PATH)
    print("[bgremove] Model ready.", flush=True)


class BackgroundRemover:
    def __init__(self) -> None:
        self.state = "loading"
        self.backend = "loading"
        self.error: str | None = None
        configured = os.environ.get("BGREMOVE_OUTPUT_DIR")
        self.output_dir = Path(configured).expanduser() if configured else DEFAULT_OUTPUT_DIR
        self._ready = threading.Event()
        self._lock = threading.Lock()
        self._net: Any = None
        threading.Thread(target=self._initialize, daemon=True).start()

    # ------------------------------------------------------------------ init
    def _initialize(self) -> None:
        try:
            _ensure_model()
            self._net = cv2.dnn.readNetFromONNX(str(MODEL_PATH))
            self.backend = "opencv-dnn-u2netp"
            self.state = "ready"
            print("[bgremove] u2netp segmentation ready (OpenCV DNN).", flush=True)
        except Exception as exc:  # noqa: BLE001 - must never crash the server
            self.state = "error"
            self.error = f"{type(exc).__name__}: {exc}"
            print(f"[bgremove] Failed to load model: {self.error}", flush=True)
        finally:
            self._ready.set()

    def wait_until_ready(self, timeout: float = 300.0) -> None:
        if not self._ready.wait(timeout):
            raise BackgroundRemovalError("The segmentation model is still starting up.")
        if self.state != "ready" or self._net is None:
            raise BackgroundRemovalError(self.error or "Segmentation model is unavailable.")

    def status(self) -> dict[str, Any]:
        return {
            "state": self.state if self._ready.is_set() else "loading",
            "backend": self.backend if self._ready.is_set() else "loading",
            "model": "u2netp" if self.state == "ready" else None,
            "output_dir": str(self.output_dir),
            "error": self.error,
        }

    def set_output_dir(self, value: str) -> None:
        """Validate and set the folder where results are auto-saved."""
        text = str(value or "").strip()
        if not text:
            return
        path = Path(text).expanduser()
        if not path.is_absolute():
            raise ValueError("Output folder must be an absolute path.")
        path.mkdir(parents=True, exist_ok=True)
        self.output_dir = path

    # -------------------------------------------------------------- inference
    @staticmethod
    def _to_blob(rgb: np.ndarray) -> np.ndarray:
        """Match the u2netp preprocessing: ImageNet normalization, BGR, NCHW."""
        image = rgb.astype(np.float32) / 255.0
        image = (image - MEAN) / STD
        return cv2.dnn.blobFromImage(
            image, 1.0, (INPUT_SIZE, INPUT_SIZE), (0, 0, 0), swapRB=True, crop=False
        )

    @staticmethod
    def _mask_to_alpha(raw: np.ndarray, size: tuple[int, int], softness: float) -> np.ndarray:
        # Squeeze removes singleton dimensions; ensure we get a 2D mask.
        # u2netp may output (1,1,H,W) -> squeeze gives (H,W), or (1,3,H,W) -> squeeze gives (3,H,W).
        # Take the first channel if needed to ensure a single-channel mask.
        mask = np.squeeze(raw).astype(np.float32)
        if mask.ndim == 3:
            # If squeeze left us with (3, H, W), take the first channel.
            mask = mask[0]
        elif mask.ndim != 2:
            # Unexpected; flatten to 2D if possible.
            mask = mask.reshape(size)
        # Normalize to [0, 1] via min-max scaling.
        low, high = float(mask.min()), float(mask.max())
        mask = np.clip((mask - low) / (high - low + 1e-6), 0.0, 1.0)
        alpha = (mask * 255.0).astype(np.uint8)
        alpha = cv2.resize(alpha, size, interpolation=cv2.INTER_LINEAR)

        # Close tiny holes (eyes, gaps in hair) without a slow matting pass.
        alpha = cv2.morphologyEx(alpha, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))

        if softness > 0:
            sigma = 0.4 + softness * 2.6
            kernel = max(3, min(15, int(round(sigma * 4)) | 1))
            alpha = cv2.GaussianBlur(alpha, (kernel, kernel), sigma)
        return alpha

    def remove(
        self, image: Image.Image, softness: float = 0.1, source_name: str = ""
    ) -> tuple[Image.Image, Path]:
        """Return a transparent RGBA image and the path it was saved to."""
        self.wait_until_ready()
        softness = min(1.0, max(0.0, float(softness)))
        rgb = np.asarray(image.convert("RGB"))
        height, width = rgb.shape[:2]
        if not height or not width:
            raise BackgroundRemovalError("The image has no pixel data.")

        blob = self._to_blob(rgb)
        with self._lock:
            self._net.setInput(blob)
            raw = self._net.forward()

        alpha = self._mask_to_alpha(raw, (width, height), softness)
        result = Image.fromarray(np.dstack((rgb, alpha)), "RGBA")
        saved = self._save(result, source_name)
        return result, saved

    def _save(self, image: Image.Image, source_name: str) -> Path:
        self.output_dir.mkdir(parents=True, exist_ok=True)
        stem = Path(source_name or "image").stem
        safe = "".join(c for c in stem if c not in '<>:"/\\|?*').strip() or "image"
        candidate = self.output_dir / f"{safe}-no-bg.png"
        counter = 1
        while candidate.exists():
            candidate = self.output_dir / f"{safe}-no-bg-{counter}.png"
            counter += 1
        image.save(candidate, format="PNG", compress_level=2)
        return candidate


bg_remover = BackgroundRemover()


def to_png_bytes(image: Image.Image) -> bytes:
    import io

    buffer = io.BytesIO()
    image.save(buffer, format="PNG", compress_level=2)
    return buffer.getvalue()
