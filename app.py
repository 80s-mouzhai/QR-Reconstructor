# Copyright (c) 2026 QR Reconstructor Authors
# License: Non-Commercial Use Only — see LICENSE file for full terms.
# https://github.com/.../qr-reconstructor

"""Flask web application for the QR Code Reconstructor tool.

Provides:
- GET  /               : Render the main interface.
- POST /api/upload     : Accept an image file upload.
- POST /api/process    : Trigger the reconstruction pipeline.
- GET  /output/<fname> : Serve generated output files.
"""

from __future__ import annotations

import logging
import os
import uuid
from pathlib import Path

from flask import (
    Flask,
    jsonify,
    render_template,
    request,
    send_from_directory,
)

from core.pipeline import Pipeline

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
BASE_DIR: Path = Path(__file__).resolve().parent
UPLOAD_DIR: Path = BASE_DIR / "uploads"
OUTPUT_DIR: Path = BASE_DIR / "output"

# Ensure directories exist
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

ALLOWED_EXTENSIONS: set[str] = {"png", "jpg", "jpeg", "bmp", "gif", "webp", "tiff"}

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Flask application
# ---------------------------------------------------------------------------
app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024  # 16 MB max upload

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _allowed_file(filename: str) -> bool:
    """Return True if the filename has an allowed image extension."""
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


@app.route("/")
def index() -> str:
    """Render the main page."""
    return render_template("index.html")


@app.route("/api/upload", methods=["POST"])
def upload() -> tuple:
    """Accept an image file upload.

    Returns JSON:
        {"success": true, "filename": "<saved-filename>"}
        {"success": false, "error": "<message>"}
    """
    if "file" not in request.files:
        return jsonify({"success": False, "error": "未选择文件"}), 400

    file = request.files["file"]
    if file.filename == "" or file.filename is None:
        return jsonify({"success": False, "error": "文件名为空"}), 400

    if not _allowed_file(file.filename):
        return jsonify({"success": False, "error": "不支持的文件格式，请上传 PNG/JPG/BMP 等图片"}), 400

    # Generate a unique filename to avoid collisions
    ext = file.filename.rsplit(".", 1)[1].lower()
    unique_name = f"{uuid.uuid4().hex}.{ext}"
    save_path = UPLOAD_DIR / unique_name

    try:
        file.save(str(save_path))
        logger.info("Uploaded file saved: %s", unique_name)
        return jsonify({"success": True, "filename": unique_name})
    except OSError as exc:
        logger.error("Failed to save upload: %s", exc)
        return jsonify({"success": False, "error": "文件保存失败"}), 500


@app.route("/api/detect", methods=["POST"])
def detect() -> tuple:
    """Detect QR code regions in an uploaded image (lightweight — no
    enhancement / recognition, only locate + crop).

    Expects JSON body: {"filename": "<uploaded-filename>"}

    Returns JSON with ``qr_regions`` (cropped base64 images, bbox, source)
    and ``original_image_base64``.
    """
    data = request.get_json(silent=True)
    if not data or "filename" not in data:
        return jsonify({"success": False, "error": "缺少 filename 参数"}), 400

    filename: str = data["filename"]
    image_path = UPLOAD_DIR / filename

    if not image_path.exists():
        return jsonify({"success": False, "error": "文件不存在或已过期，请重新上传"}), 404

    try:
        pipeline = Pipeline()
        result = pipeline.detect_regions(str(image_path))
        result["success"] = True
        logger.info("Detected %d QR code region(s).", len(result["qr_regions"]))
        return jsonify(result)
    except FileNotFoundError as exc:
        logger.error("Image file not found: %s", exc)
        return jsonify({"success": False, "error": "图片文件读取失败"}), 400
    except Exception as exc:
        logger.exception("Detection error: %s", exc)
        return jsonify({"success": False, "error": f"检测失败: {exc}"}), 500


@app.route("/api/process", methods=["POST"])
def process() -> tuple:
    """Run the QR code reconstruction pipeline.

    Expects JSON body: {"filename": "<uploaded-filename>"}

    Returns JSON with the full pipeline result (see Pipeline.process docs).
    """
    data = request.get_json(silent=True)
    if not data or "filename" not in data:
        return jsonify({"success": False, "error": "缺少 filename 参数"}), 400

    filename: str = data["filename"]
    image_path = UPLOAD_DIR / filename

    if not image_path.exists():
        return jsonify({"success": False, "error": "文件不存在或已过期，请重新上传"}), 404

    try:
        pipeline = Pipeline()
        result = pipeline.process(str(image_path))
        result["success"] = True
        logger.info(
            "Pipeline completed: %d deduplicated results from %d attempts.",
            result["dedup_count"], result["total_attempts"],
        )
        return jsonify(result)
    except FileNotFoundError as exc:
        logger.error("Image file not found: %s", exc)
        return jsonify({"success": False, "error": "图片文件读取失败"}), 400
    except Exception as exc:
        logger.exception("Pipeline error: %s", exc)
        return jsonify({"success": False, "error": f"处理失败: {exc}"}), 500


@app.route("/api/manual_crop", methods=["POST"])
def manual_crop() -> tuple:
    """Process a manually selected crop region from the user.

    Expects JSON body::

        {
            "filename": "<uploaded-filename>",
            "x": 100, "y": 200,
            "width": 150, "height": 150
        }

    Crops the specified region from the original image and runs the
    full enhancement + recognition + reconstruction pipeline on it,
    bypassing QR code localisation.
    """
    import cv2 as _cv2
    import numpy as _np

    data = request.get_json(silent=True)
    if not data:
        return jsonify({"success": False, "error": "请求格式错误"}), 400

    required = ("filename", "x", "y", "width", "height")
    for field in required:
        if field not in data:
            return (
                jsonify({"success": False, "error": f"缺少 {field} 参数"}),
                400,
            )

    filename: str = data["filename"]
    x = int(data["x"])
    y = int(data["y"])
    w = int(data["width"])
    h = int(data["height"])

    image_path = UPLOAD_DIR / filename
    if not image_path.exists():
        return (
            jsonify(
                {"success": False,
                 "error": "文件不存在或已过期，请重新上传"},
            ),
            404,
        )

    if w <= 0 or h <= 0:
        return jsonify({"success": False, "error": "框选区域无效"}), 400

    try:
        image = _cv2.imread(str(image_path))
        if image is None:
            return jsonify({"success": False, "error": "图片读取失败"}), 400

        h_img, w_img = image.shape[:2]
        # Clamp crop coordinates to image bounds
        x = max(0, min(x, w_img - 1))
        y = max(0, min(y, h_img - 1))
        w = min(w, w_img - x)
        h = min(h, h_img - y)

        crop = image[y:y + h, x:x + w].copy()

        pipeline = Pipeline()
        result = pipeline.process_crop(crop)
        result["success"] = True
        logger.info(
            "Manual crop processed: crop %dx%d, %d results.",
            w, h, result["dedup_count"],
        )
        return jsonify(result)
    except Exception as exc:
        logger.exception("Manual crop error: %s", exc)
        return jsonify({"success": False, "error": f"裁剪处理失败: {exc}"}), 500


@app.route("/output/<path:filename>")
def serve_output(filename: str):
    """Serve a file from the output directory."""
    return send_from_directory(str(OUTPUT_DIR), filename)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    print("=" * 55)
    print("  QR Reconstructor  v1.0")
    print("  作者 · 80s-mouzhai  ·  github.com/80s-mouzhai")
    print("  欢迎技术交流与指导")
    print("=" * 55)
    app.run(host="0.0.0.0", port=8080, debug=True)
