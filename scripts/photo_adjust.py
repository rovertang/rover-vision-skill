#!/usr/bin/env python3
"""Apply explicit, non-generative repairs and tonal adjustments."""

import argparse
import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from photo_io import check_output, open_image, save_image


def bounded(minimum, maximum):
    def convert(raw):
        value = float(raw)
        if not minimum <= value <= maximum:
            raise argparse.ArgumentTypeError(f"Expected a value from {minimum} to {maximum}.")
        return value
    return convert


def luminance(rgb):
    return cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)


def restore(image, args):
    pixels = np.array(image)
    if args.repair_mask:
        mask = np.array(open_image(args.repair_mask, "L"))
        if mask.shape != pixels.shape[:2]:
            raise ValueError("Repair mask dimensions must match the oriented source image.")
        if not np.any(mask > 127):
            raise ValueError("The repair mask selects no pixels.")
        pixels = cv2.inpaint(pixels, np.uint8(mask > 127) * 255, 3, cv2.INPAINT_TELEA)
    if args.denoise:
        pixels = cv2.fastNlMeansDenoisingColored(pixels, None, args.denoise, args.denoise, 7, 21)
    if args.sharpen:
        light = luminance(pixels.astype(np.float32))
        detail = light - cv2.GaussianBlur(light, (0, 0), args.radius)
        change = np.sign(detail) * np.maximum(np.abs(detail) - args.threshold, 0) * args.sharpen
        # Add the same signed change to RGB and limit it before channel clipping.
        change = np.clip(change, -pixels.min(axis=2).astype(np.float32), 255 - pixels.max(axis=2))
        pixels = np.uint8(np.rint(pixels.astype(np.float32) + change[:, :, None]))
    return pixels


def tone(image, args):
    rgb = np.asarray(image, dtype=np.float32) / 255
    if args.exposure:
        linear = np.where(rgb <= .04045, rgb / 12.92, ((rgb + .055) / 1.055) ** 2.4)
        exposed = linear * (2 ** args.exposure)
        rgb = np.where(exposed <= .0031308, 12.92 * exposed, 1.055 * exposed ** (1 / 2.4) - .055)
    light = luminance(np.clip(rgb, 0, 1))
    shadow = args.shadows * (1 - light) ** 2 * np.sqrt(light) * 0.55
    highlight = args.highlights * light ** 2 * np.sqrt(1 - light) * 0.55
    rgb = rgb + (shadow + highlight)[:, :, None]
    gains = np.array([1 + .22 * args.warmth + .10 * args.tint, 1 - .16 * args.tint,
                      1 - .22 * args.warmth + .10 * args.tint], dtype=np.float32)
    return np.uint8(np.rint(np.clip(rgb * gains, 0, 1) * 255))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    restore_parser = commands.add_parser("restore")
    restore_parser.add_argument("--sharpen", type=bounded(0, 2), default=0)
    restore_parser.add_argument("--radius", type=bounded(.2, 8), default=1.1)
    restore_parser.add_argument("--threshold", type=bounded(0, 30), default=2)
    restore_parser.add_argument("--denoise", type=bounded(0, 20), default=0)
    restore_parser.add_argument("--repair-mask", type=Path)
    restore_parser.set_defaults(process=restore)
    tone_parser = commands.add_parser("tone")
    tone_parser.add_argument("--exposure", type=bounded(-4, 4), default=0, help="Exposure in EV.")
    for setting in ("shadows", "highlights", "warmth", "tint"):
        tone_parser.add_argument("--" + setting, type=bounded(-1, 1), default=0)
    tone_parser.set_defaults(process=tone)
    for command in (restore_parser, tone_parser):
        command.add_argument("input", type=Path)
        command.add_argument("--out", required=True, type=Path)
        command.add_argument("--force", action="store_true")
    args = parser.parse_args()
    try:
        check_output(args.out, [args.input, getattr(args, "repair_mask", None)], args.force)
        source = open_image(args.input, "RGBA")
        alpha = source.getchannel("A")
        has_transparency = alpha.getextrema()[0] < 255
        if has_transparency and args.out.suffix.lower() in (".jpg", ".jpeg"):
            raise ValueError("Use PNG or WebP to preserve input transparency.")
        image = source.convert("RGB")
        pixels = args.process(image, args)
        original = np.asarray(image)
        result = Image.fromarray(pixels)
        if has_transparency:
            result.putalpha(alpha)
        save_image(result, args.out, args.force, image.info.get("icc_profile"))
        print(json.dumps({"output": str(args.out), "dimensions": list(result.size),
                          "changed_pixel_fraction": round(float(np.mean(np.any(original != pixels, axis=2))), 5),
                          "white_before": round(float(np.mean(np.all(original == 255, axis=2))), 5),
                          "white_after": round(float(np.mean(np.all(pixels == 255, axis=2))), 5)}, ensure_ascii=False))
    except (OSError, ValueError, cv2.error) as error:
        parser.exit(1, f"Error: {error}\n")


if __name__ == "__main__":
    main()
