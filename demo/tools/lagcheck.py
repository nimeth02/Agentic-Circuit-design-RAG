# How far behind is the picture of the encoded video? For each still verify-<t>.jpg, find the
# recorded frame it looks most like and report how much earlier that frame was on screen.
# usage: python lagcheck.py <demo dir> <t1,t2,...>
import json, sys, pathlib
from PIL import Image, ImageChops, ImageStat
d = pathlib.Path(sys.argv[1]); times = sys.argv[2].split(",")
frames = json.loads((d / "frames.json").read_text())["frames"]
small = lambda p: Image.open(p).convert("L").resize((320, 180), Image.BILINEAR)
cache = {}
def rec(i):
    if i not in cache: cache[i] = small(d / "frames" / frames[i]["file"])
    return cache[i]
def at(t):   # index of the frame on screen at time t
    lo = 0
    for i, f in enumerate(frames):
        if f["t"] <= t: lo = i
        else: break
    return lo
worst = 0
for ts in times:
    t = float(ts); still = small(d / f"verify-{ts}.jpg")
    best = None
    for back in [x / 4 for x in range(0, 41)]:           # 0 to 10 s back, in quarter seconds
        i = at(t - back)
        diff = ImageStat.Stat(ImageChops.difference(still, rec(i))).mean[0]
        if best is None or diff < best[0] - 0.05: best = (diff, back)
    now = ImageStat.Stat(ImageChops.difference(still, rec(at(t)))).mean[0]
    worst = max(worst, best[1])
    print(f"t={t:6.1f}s  lag {best[1]:4.2f}s  (difference to the right frame {now:5.2f}, to the best match {best[0]:5.2f})")
print("worst lag:", worst, "s")
