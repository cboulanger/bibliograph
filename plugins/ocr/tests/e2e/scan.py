"""Writes a PDF that contains only an image of a text: `scan.py <path> <text>`."""

import sys
import textwrap

from PIL import Image, ImageDraw, ImageFont

if __name__ == "__main__":
    path, text = sys.argv[1:]
    page = Image.new("L", (1240, 900), 255)
    ImageDraw.Draw(page).multiline_text((80, 80), "\n".join(textwrap.wrap(text, 50)), 0, ImageFont.load_default(36))
    page.save(path, "PDF", resolution=150)
