# Contact sheets of the recording: the frame on screen at each given time.
# usage: python sheet.py <demo dir> <name> <t1,t2,...>
import json, sys, pathlib
from PIL import Image, ImageDraw
d = pathlib.Path(sys.argv[1]); name = sys.argv[2]; times = [float(t) for t in sys.argv[3].split(",")]
frames = json.loads((d / "frames.json").read_text())["frames"]
W, Hh, cols = 800, 450, 2
rows = (len(times) + cols - 1) // cols
sheet = Image.new("RGB", (W * cols, Hh * rows), "white")
for i, t in enumerate(times):
    f = max((f for f in frames if f["t"] <= t), key=lambda f: f["t"], default=frames[0])
    im = Image.open(d / "frames" / f["file"]).convert("RGB").resize((W, Hh), Image.LANCZOS)
    ImageDraw.Draw(im).rectangle([0, 0, 92, 22], fill="black"); ImageDraw.Draw(im).text((6, 5), f"{t:6.1f} s", fill="white")
    sheet.paste(im, ((i % cols) * W, (i // cols) * Hh))
sheet.save(d / f"sheet-{name}.jpg", quality=88)
print("wrote", f"sheet-{name}.jpg", sheet.size)
