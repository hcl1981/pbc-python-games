#!/usr/bin/env python3
"""Zeigt, was die runden Display-Ecken des PBC+ verdecken (Radius 42 px, am Gerät gemessen,
siehe PBConPC/frontend/skin.c).   ecken.py bild.png [bild2.png ...] -> bild_ecken.png
Verdeckte Pixel werden kräftig rot überlagert, damit man sieht, was verloren geht.
Mit --schwarz werden sie schwarz (so sieht es am Gerät aus)."""
import sys
from PIL import Image
R = 42


def hidden(x, y, w=240, h=280):
    cx = R if x < R else (w - 1 - R if x > w - 1 - R else None)
    cy = R if y < R else (h - 1 - R if y > h - 1 - R else None)
    if cx is None or cy is None:
        return False
    return (x - cx) ** 2 + (y - cy) ** 2 > R * R


if __name__ == '__main__':
    black = '--schwarz' in sys.argv
    for f in [a for a in sys.argv[1:] if not a.startswith('--')]:
        im = Image.open(f).convert('RGB')
        px = im.load()
        for y in range(im.height):
            for x in range(im.width):
                if hidden(x, y, im.width, im.height):
                    r, g, b = px[x, y]
                    px[x, y] = (0, 0, 0) if black else (min(255, 150 + r // 3), g // 4, b // 4)
        out = f[:-4] + '_ecken.png'
        im.save(out)
        print(out)
