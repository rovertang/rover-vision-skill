#!/usr/bin/env python3
"""Verify that an edit retained the opaque region of its RGBA input mask."""

import argparse
from pathlib import Path

from PIL import Image, ImageChops


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("mask", type=Path)
    parser.add_argument("candidate", type=Path)
    args = parser.parse_args()

    try:
        with (
            Image.open(args.source) as source,
            Image.open(args.mask) as mask,
            Image.open(args.candidate) as candidate,
        ):
            if mask.format != "PNG" or "A" not in mask.getbands():
                parser.exit(1, "The mask must be a PNG with an alpha channel.\n")
            if source.size != mask.size or source.size != candidate.size:
                parser.exit(
                    1,
                    f"Dimensions differ: source {source.size}, mask {mask.size}, "
                    f"candidate {candidate.size}.\n",
                )
            alpha = mask.getchannel("A")
            protected = alpha.point(lambda value: 255 if value == 255 else 0)
            protected_count = protected.histogram()[255]
            if protected_count == 0 or alpha.getextrema()[0] != 0:
                parser.exit(1, "The mask needs both opaque and transparent pixels.\n")

            delta = ImageChops.difference(source.convert("RGB"), candidate.convert("RGB"))
            red, green, blue = delta.split()
            channel_maximum = ImageChops.lighter(ImageChops.lighter(red, green), blue)
            protected_delta = ImageChops.multiply(channel_maximum, protected)
            changed = sum(protected_delta.histogram()[1:])
            if changed:
                parser.exit(1, f"Protected pixels changed: {changed} of {protected_count}.\n")
            print(f"All {protected_count} protected pixels match.")
    except (OSError, ValueError) as error:
        parser.exit(1, f"Error: {error}\n")


if __name__ == "__main__":
    main()
