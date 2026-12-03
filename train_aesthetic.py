"""Learn a small, inspectable visual-style profile bank from the local corpus.

This is not a generative fine-tune.  It learns colour/contrast/paper profiles
from openly licensed art so the layout engine can choose a palette instead of
inventing one from a text prompt.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from PIL import Image

from models import ASSETS, save

INDEX = ASSETS / "aesthetic_index.json"
OUT = ASSETS / "aesthetic_profiles.json"


def profile(path):
    with Image.open(path) as im:
        im = im.convert("RGB")
        im.thumbnail((160, 160))
        arr = np.asarray(im).reshape(-1, 3).astype("float32") / 255.0
        lum = arr @ np.array([.2126, .7152, .0722], dtype="float32")
        sat = arr.max(1) - arr.min(1)
        q = im.quantize(colors=5, method=Image.Quantize.MEDIANCUT)
        pal = q.getpalette()[:15]
        colors = ["%02X%02X%02X" % tuple(pal[i:i + 3]) for i in range(0, 15, 3)]
        return {
            "palette": colors,
            "brightness": round(float(lum.mean()), 4),
            "contrast": round(float(lum.std()), 4),
            "saturation": round(float(sat.mean()), 4),
            "warmth": round(float((arr[:, 0] - arr[:, 2]).mean()), 4),
        }


def main():
    data = json.loads(INDEX.read_text("utf-8"))
    rows = []
    for r in data.get("records", []):
        p = Path(r.get("image") or "")
        if not p.is_file():
            continue
        try:
            rows.append({**r, "profile": profile(p)})
        except Exception:
            pass
    art = [r for r in rows if r.get("kind") == "art"]
    if not art:
        raise SystemExit("没有可用的艺术图片")
    # Cluster into five palette families with a tiny deterministic k-means.
    X = np.array([[r["profile"][k] for k in ("brightness", "contrast", "saturation", "warmth")]
                  for r in art], dtype="float32")
    X = (X - X.mean(0)) / (X.std(0) + 1e-6)
    rng = np.random.default_rng(72)
    centers = X[rng.choice(len(X), 5, replace=False)]
    for _ in range(30):
        label = ((X[:, None, :] - centers[None, :, :]) ** 2).sum(2).argmin(1)
        for j in range(5):
            if (label == j).any():
                centers[j] = X[label == j].mean(0)
    families = []
    for j in range(5):
        members = [r for r, l in zip(art, label) if l == j]
        if not members:
            continue
        families.append({
            "family": "visual-" + str(len(families) + 1),
            "count": len(members),
            "palette": members[len(members) // 2]["profile"]["palette"],
            "brightness": round(float(np.mean([r["profile"]["brightness"] for r in members])), 4),
            "contrast": round(float(np.mean([r["profile"]["contrast"] for r in members])), 4),
            "saturation": round(float(np.mean([r["profile"]["saturation"] for r in members])), 4),
            "warmth": round(float(np.mean([r["profile"]["warmth"] for r in members])), 4),
            "examples": [r.get("source") for r in members[:4]],
        })
    save(OUT, {
        "version": 1,
        "method": "colour/contrast/tonal k-means profile bank; no neural fine-tune",
        "records": len(rows),
        "art": len(art),
        "families": families,
        "source": "Met Open Access public-domain art; character references are separate",
    })
    print(json.dumps({"records": len(rows), "art": len(art), "families": len(families),
                      "output": str(OUT)}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
