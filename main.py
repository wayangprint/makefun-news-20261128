#!/usr/bin/env python3
"""news-image-20261128 -- Saturday 28 November 2026 on a single front page.

The picture this entry ships is a photorealistic broadsheet front page
first rendered by the image tool in the build session at 1600x1600,
then shrunk to 1024x1024 with a Lanczos resample (Pillow, quality 90)
so it fits the competition's 1024x1024 ceiling. What ships is
source.jpg, a 1024x1024 JPEG of 337403 bytes, its picture unchanged
apart from the resize. One page carries the whole day:

  * LEAD -- a blast at a mining-explosives store beside a school in
    Asadabad, Kunar: seven pupils dead, up to ninety-nine hurt, and
    officials warning the toll may still climb.
  * Russia says its defences brought down 1,246 Ukrainian drones in one
    night, more than 400 of them aimed at Moscow -- a record claim nobody
    has verified independently. Ukraine counts 162 drones sent its way
    and 141 of them stopped, and Kyiv puts a Black Sea ceasefire on
    the table.
  * Saudi air defences destroy a Houthi cruise missile headed for
    Riyadh, the third kind of weapon aimed at the kingdom in 72 hours.
  * An Israeli strike kills two MSF staff outside a clinic in Gaza City
    on Friday night; seventeen MSF staff have now died in Gaza.
  * Victoria turns Liberal after twelve years of Labor, and Jess Wilson
    is set to become the first woman premier the state has voted in.
  * Taiwan votes in local polls across 22 cities and counties, plus a
    nuclear referendum; the KMT keeps Taipei and New Taipei while China
    sends 33 jets and 8 warships around the island.
  * Spain goes to a snap poll on Sunday 29 November, with the People's
    Party ahead in the polls and Vox close behind.
  * Germany's Bundestag passes a record 556-billion-euro budget for
    2027 by 317 votes to 260, with 210.4 billion euro of new borrowing
    and 12 billion euro of aid for Ukraine.
  * A UTC timeline runs down the right edge and a ticker along the foot.

How the entry works: this script reads the shipped JPEG, checks it
against the fingerprint recorded below (byte size, frame size and
sha256 -- the fingerprint of the 1024x1024 file that ships, not of
the 1600x1600 original), and then writes those exact bytes out as
entry.png. Nothing is fetched, nothing is random, nothing reads the
clock, so two runs produce the same file byte for byte. Only the
Python standard library is used.
"""

import argparse
import hashlib
import os
import sys
from pathlib import Path

SOURCE_NAME = "source.jpg"
OUTPUT_NAME = "entry.png"

# Identity of the shipped source.jpg: the digest, frame size and byte
# count below belong to the 1024x1024 downscale that is actually in
# the repo (337403 bytes). The image tool's 1600x1600 original was
# resized with a Lanczos resample (Pillow, quality 90) to meet the
# competition's 1024x1024 ceiling; nothing else about the picture
# changed, and the digest here is that resized file's own hash.
EXPECTED_DIGEST = (
    "c98b3aa276227876b0ad17ce20d6cb176984a521f9efd9dce02cb43d44b78e62"
)
EXPECTED_WIDTH = 1024
EXPECTED_HEIGHT = 1024
MAX_BYTES = 1024 * 1024  # the competition's 1 MiB ceiling for the image

_SOI = b"\xff\xd8"
_EOI = b"\xff\xd9"
# Markers with no length field after them.
_BARE_MARKERS = frozenset(
    (0x01, 0xD0, 0xD1, 0xD2, 0xD3, 0xD4, 0xD5, 0xD6, 0xD7, 0xD8)
)
# Start-of-frame markers whose payload holds the frame size.
_FRAME_MARKERS = frozenset((0xC0, 0xC1, 0xC2))


class BadSource(Exception):
    """The shipped image, or the output path, is not usable."""


def measure_jpeg(data):
    """Walk a JPEG's marker chain and return its (width, height).

    A start-of-frame segment stores one precision byte, then the height
    and the width as big-endian 16-bit numbers.
    """
    if data[:2] != _SOI:
        raise BadSource("source is not a JPEG (missing SOI marker)")
    pos = 2
    while pos + 1 < len(data):
        if data[pos] != 0xFF:
            raise BadSource("broken JPEG marker at byte %d" % pos)
        marker = data[pos + 1]
        if marker in _BARE_MARKERS:
            pos += 2
            continue
        if marker == 0xD9:
            break
        if pos + 4 > len(data):
            raise BadSource("JPEG segment header is cut short")
        length = int.from_bytes(data[pos + 2:pos + 4], "big")
        if length < 2 or pos + 2 + length > len(data):
            raise BadSource("JPEG segment runs past the end of the file")
        if marker in _FRAME_MARKERS:
            if length < 7:
                raise BadSource("SOF segment too short to hold a size")
            height = int.from_bytes(data[pos + 5:pos + 7], "big")
            width = int.from_bytes(data[pos + 7:pos + 9], "big")
            return width, height
        pos += 2 + length
    raise BadSource("no start-of-frame segment found in the JPEG")


def check_source(data):
    """Enforce every gate on the shipped bytes; return (width, height, sha256)."""
    if len(data) > MAX_BYTES:
        raise BadSource(
            "image is %d bytes, over the 1 MiB cap" % len(data))
    if not data.endswith(_EOI):
        raise BadSource("JPEG is truncated (missing EOI marker)")
    width, height = measure_jpeg(data)
    if (width, height) != (EXPECTED_WIDTH, EXPECTED_HEIGHT):
        raise BadSource(
            "image is %dx%d, expected %dx%d"
            % (width, height, EXPECTED_WIDTH, EXPECTED_HEIGHT))
    digest = hashlib.sha256(data).hexdigest()
    if digest != EXPECTED_DIGEST:
        raise BadSource("sha256 mismatch: got %s" % digest)
    return width, height, digest


def source_file():
    """source.jpg sits beside this script, wherever the repo is checked out."""
    return Path(__file__).resolve().parent / SOURCE_NAME


def load_source():
    """Read the shipped JPEG, with a plain-language error when it is gone."""
    path = source_file()
    try:
        return path.read_bytes()
    except OSError as exc:
        raise BadSource(
            "source image missing or unreadable: %s (%s)\n"
            "expected sha256 %s -- recreate source.jpg with the image "
            "generation step, or restore it from the repository"
            % (path, exc, EXPECTED_DIGEST))


def decide_outdir(cli_choice):
    """--out wins, then $MAKEFUN_OUTPUT_DIR, then /output."""
    if cli_choice:
        folder = cli_choice
    else:
        folder = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    return Path(folder) / OUTPUT_NAME


def run(argv):
    """Entry point logic: --verify only checks, otherwise write entry.png."""
    parser = argparse.ArgumentParser(
        prog="main.py",
        description="Check source.jpg and write it out as entry.png.")
    parser.add_argument("--out", default=None,
                        help="output directory (default: $MAKEFUN_OUTPUT_DIR or /output)")
    parser.add_argument("--verify", action="store_true",
                        help="only check source.jpg, do not write entry.png")
    opts = parser.parse_args(argv[1:])

    data = load_source()
    try:
        width, height, digest = check_source(data)
    except BadSource as exc:
        raise BadSource(
            "%s\nsource: %s (expected sha256 %s) -- recreate source.jpg "
            "with the image generation step, or restore it from the "
            "repository" % (exc, source_file(), EXPECTED_DIGEST))

    if opts.verify:
        print("source.jpg OK: %dx%d JPEG, %d bytes, sha256 %s"
              % (width, height, len(data), digest))
        return 0

    target = decide_outdir(opts.out)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    except OSError as exc:
        raise BadSource("cannot write %s: %s" % (target, exc))
    print("wrote %s (%dx%d JPEG, %d bytes, sha256 %s)"
          % (target, width, height, len(data), digest))
    return 0


def main(argv):
    try:
        return run(argv)
    except BadSource as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
