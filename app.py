"""FastAPI backend for the AI image upscaler."""
from __future__ import annotations

import asyncio
import io
import re
import subprocess
import sys
import zipfile
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from PIL import Image, UnidentifiedImageError

from upscaler import EnhancementError, to_png_bytes, upscaler
from bgremove import BackgroundRemovalError, bg_remover
from bgremove import to_png_bytes as bg_to_png_bytes

ROOT = Path(__file__).resolve().parent
STATIC_DIR = ROOT / "static"
OUTPUTS_DIR = ROOT / "outputs"
OUTPUTS_DIR.mkdir(exist_ok=True)
MAX_UPLOAD_BYTES = 25 * 1024 * 1024
MAX_SIDE = 4000

app = FastAPI(title="AI Image Upscaler", docs_url=None, redoc_url=None)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/status")
def status() -> dict:
    return upscaler.status()


@app.get("/health")
def health() -> dict:
    return {"ok": True}


def _check_options(scale: int, denoise: float, sharpness: float) -> None:
    if scale not in (2, 4):
        raise HTTPException(status_code=422, detail="Scale must be 2 or 4.")
    if not 0.0 <= denoise <= 1.0:
        raise HTTPException(status_code=422, detail="Denoise must be between 0 and 1.")
    if not 0.0 <= sharpness <= 2.0:
        raise HTTPException(status_code=422, detail="Sharpness must be between 0 and 2.")


async def _read_image(file: UploadFile) -> Image.Image:
    raw = await file.read()
    if len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail=f"{file.filename}: larger than 25 MB.")
    if not raw:
        raise HTTPException(status_code=422, detail=f"{file.filename}: no image data.")
    try:
        image = Image.open(io.BytesIO(raw))
        image.load()
    except (UnidentifiedImageError, OSError) as exc:
        raise HTTPException(
            status_code=422, detail=f"{file.filename}: could not read image ({exc})"
        ) from exc
    if max(image.size) > MAX_SIDE:
        raise HTTPException(
            status_code=422,
            detail=f"{file.filename}: exceeds {MAX_SIDE}px per side.",
        )
    return image


def _safe_name(value: str, fallback: str, limit: int = 80) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "-", (value or "").strip())
    cleaned = cleaned.strip("-._")
    return (cleaned or fallback)[:limit]


def _folder(name: str) -> str:
    if not name.strip():
        name = "enhanced-" + datetime.now().strftime("%Y%m%d-%H%M%S")
    return _safe_name(name, "enhanced")


def _safe_stem(filename: str | None) -> str:
    stem = Path(filename or "image").stem
    return _safe_name(stem, "image", 60)


def _save(image: Image.Image, folder: str, filename: str) -> Path:
    directory = OUTPUTS_DIR / folder
    directory.mkdir(parents=True, exist_ok=True)
    candidate = directory / filename
    suffix = Path(filename).suffix
    stem = Path(filename).stem
    counter = 2
    while candidate.exists():
        candidate = directory / f"{stem}-{counter}{suffix}"
        counter += 1
    image.save(candidate, format="PNG")
    return candidate


def _warning_header() -> str:
    warning = " ".join((upscaler.warning or "").split())[:200]
    return warning.encode("ascii", "replace").decode("ascii")


def _save_headers(folder: str | None, count: int) -> dict[str, str]:
    if not folder:
        return {"X-Saved-Count": "0"}
    return {
        "X-Saved-Path": f"outputs/{folder}",
        "X-Saved-Count": str(count),
    }


@app.post("/api/enhance")
async def enhance(
    file: UploadFile = File(...),
    scale: int = Form(4),
    denoise: float = Form(0.0),
    sharpness: float = Form(0.6),
    folder: str = Form(""),
    save: str = Form("false"),
) -> Response:
    _check_options(scale, denoise, sharpness)
    source = await _read_image(file)

    try:
        result = await asyncio.to_thread(
            upscaler.enhance, source, scale, denoise, sharpness
        )
    except EnhancementError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001 - keep the API responsive on failure
        raise HTTPException(status_code=500, detail=f"Enhancement failed: {exc}") from exc

    saved_folder = None
    if save.lower() in ("1", "true", "yes", "on"):
        saved_folder = _folder(folder)
        _save(result, saved_folder, f"{_safe_stem(file.filename)}-enhanced.png")

    headers = {
        "Content-Disposition": 'inline; filename="enhanced.png"',
        "X-Backend": upscaler.backend,
        "X-Device": upscaler.device,
        "X-Warning": _warning_header(),
        "X-Original-Size": f"{source.width}x{source.height}",
        "X-Output-Size": f"{result.width}x{result.height}",
    }
    headers.update(_save_headers(saved_folder, 1 if saved_folder else 0))
    return Response(content=to_png_bytes(result), media_type="image/png", headers=headers)


@app.post("/api/enhance/batch")
async def enhance_batch(
    files: list[UploadFile] = File(...),
    scale: int = Form(4),
    denoise: float = Form(0.0),
    sharpness: float = Form(0.6),
    folder: str = Form(""),
    save: str = Form("false"),
) -> Response:
    """Enhance several images in a single engine run and return a ZIP."""
    _check_options(scale, denoise, sharpness)
    if len(files) < 2:
        raise HTTPException(status_code=422, detail="Use /api/enhance for one image.")

    images = [await _read_image(file) for file in files]
    try:
        results = await asyncio.to_thread(
            upscaler.enhance_many, images, scale, denoise, sharpness
        )
    except EnhancementError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"Batch failed: {exc}") from exc

    saved_folder = None
    if save.lower() in ("1", "true", "yes", "on"):
        saved_folder = _folder(folder)
        for index, (file, result) in enumerate(zip(files, results)):
            _save(result, saved_folder, f"{index + 1:03d}-{_safe_stem(file.filename)}.png")

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_STORED) as archive:
        for index, result in enumerate(results):
            archive.writestr(f"enhanced_{index + 1:03d}.png", to_png_bytes(result))

    headers = {
        "Content-Disposition": 'attachment; filename="enhanced-images.zip"',
        "X-Backend": upscaler.backend,
        "X-Device": upscaler.device,
        "X-Warning": _warning_header(),
        "X-Processed": str(len(results)),
    }
    headers.update(_save_headers(saved_folder, len(results) if saved_folder else 0))
    return Response(content=buffer.getvalue(), media_type="application/zip", headers=headers)


@app.get("/api/bgremove/status")
def bgremove_status() -> dict:
    return bg_remover.status()


@app.post("/api/bgremove")
async def bgremove(
    file: UploadFile = File(...),
    softness: float = Form(0.1),
    output_dir: str = Form(""),
) -> Response:
    if not 0.0 <= softness <= 1.0:
        raise HTTPException(status_code=422, detail="Softness must be between 0 and 1.")
    source = await _read_image(file)
    if output_dir.strip():
        try:
            bg_remover.set_output_dir(output_dir)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
    try:
        result, saved = await asyncio.to_thread(
            bg_remover.remove, source, softness, file.filename or "image"
        )
    except BackgroundRemovalError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"Background removal failed: {exc}") from exc

    return Response(
        content=bg_to_png_bytes(result),
        media_type="image/png",
        headers={
            "Content-Disposition": 'inline; filename="removed-bg.png"',
            "X-Saved-Path": quote(str(saved)),
        },
    )


@app.get("/api/folders")
def folders() -> dict:
    entries = []
    for directory in sorted(OUTPUTS_DIR.iterdir()):
        if directory.is_dir():
            files = list(directory.glob("*.png"))
            entries.append({
                "name": directory.name,
                "count": len(files),
                "bytes": sum(item.stat().st_size for item in files),
            })
    return {"folders": entries}


@app.post("/api/open-folder")
def open_folder(folder: str = Form(...)) -> dict:
    target = OUTPUTS_DIR / _safe_name(folder, "enhanced")
    if not target.is_dir():
        raise HTTPException(status_code=404, detail="That folder does not exist yet.")
    if sys.platform.startswith("win"):
        subprocess.Popen(["explorer", str(target)])
    return {"path": str(target)}
