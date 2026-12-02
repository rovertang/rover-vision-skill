"""Shared image I/O for the local tools."""

from pathlib import Path

from PIL import Image, ImageOps

from output_file import staged_file

SUFFIXES = {".png": "PNG", ".jpg": "JPEG", ".jpeg": "JPEG", ".webp": "WEBP"}


def open_image(path, mode):
    with Image.open(path) as image:
        return ImageOps.exif_transpose(image).convert(mode)


def check_output(path, inputs, replace=False):
    if path.resolve() in {Path(item).resolve() for item in inputs if item}:
        raise ValueError(f"Output path points to an input: {path}")
    if path.exists() and not replace:
        raise FileExistsError(f"Output exists: {path}")
    if path.suffix.lower() not in SUFFIXES:
        raise ValueError("Use a PNG, JPEG, or WebP output extension.")


def save_image(image, path, replace=False, icc_profile=None):
    format_name = SUFFIXES[path.suffix.lower()]
    options = {"quality": 95, "subsampling": 0} if format_name == "JPEG" else {}
    if format_name == "WEBP":
        options = {"lossless": True}
    if icc_profile:
        options["icc_profile"] = icc_profile
    with staged_file(path, replace) as temporary:
        image.save(temporary, format=format_name, **options)
