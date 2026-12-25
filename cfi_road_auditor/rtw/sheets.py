"""Make 2x2 review contact sheets from extracted 1 fps frames.

Usage: python -m cfi_road_auditor.rtw.sheets <frames_dir> <out_dir> [--every 4]
Writes <out_dir>/<clip>_sNNN.jpg (4 consecutive sampled frames each) and <out_dir>/<clip>_index.txt.
"""
from __future__ import annotations

import argparse
import glob
import os

from PIL import Image, ImageDraw


def make(frames_dir: str, out_dir: str, every: int = 4, clip: str | None = None) -> list:
    clip = clip or os.path.basename(os.path.dirname(os.path.abspath(frames_dir))) or "clip"
    fr = sorted(glob.glob(os.path.join(frames_dir, "frame_*.jpg")))
    pick = fr[::every]
    os.makedirs(out_dir, exist_ok=True)
    out = []
    for s in range(0, len(pick), 4):
        grp = pick[s:s + 4]
        im0 = Image.open(grp[0])
        portrait = im0.height > im0.width
        cw, ch = (600, 800) if portrait else (800, 450)
        sheet = Image.new("RGB", (cw * 2, ch * 2), "black")
        for i, p in enumerate(grp):
            im = Image.open(p).convert("RGB")
            im.thumbnail((cw, ch))
            c = Image.new("RGB", (cw, ch), "black")
            c.paste(im, ((cw - im.width) // 2, (ch - im.height) // 2))
            d = ImageDraw.Draw(c)
            idx = int(os.path.basename(p)[6:12])
            d.rectangle([0, 0, 230, 22], fill="black")
            d.text((5, 5), f"{clip} f{idx} (#{i + 1})", fill="yellow")
            sheet.paste(c, ((i % 2) * cw, (i // 2) * ch))
        name = os.path.join(out_dir, f"{clip}_s{s // 4 + 1:03d}.jpg")
        sheet.save(name, quality=85)
        out.append((name, [int(os.path.basename(p)[6:12]) for p in grp]))
    with open(os.path.join(out_dir, f"{clip}_index.txt"), "w") as f:
        for name, idxs in out:
            f.write(f"{os.path.basename(name)}\t{' '.join(map(str, idxs))}\n")
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("frames_dir")
    ap.add_argument("out_dir")
    ap.add_argument("--every", type=int, default=4)
    ap.add_argument("--clip")
    a = ap.parse_args()
    res = make(a.frames_dir, a.out_dir, a.every, a.clip)
    print(f"{len(res)} sheets, {sum(len(i) for _, i in res)} frames -> {a.out_dir}")


if __name__ == "__main__":
    main()
