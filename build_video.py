#!/usr/bin/env python3
"""Render one weird-facts short (1080x1920, 30 fps) from data/facts.json.

  python build_video.py venus-day-longer-than-year --hook contradiction   # English (default)
  python build_video.py venus-day-longer-than-year --lang ar               # Arabic

Pipeline: free TTS (edge-tts, no key) -> scene timing from audio length ->
Pillow draws each frame (Ken Burns on photos, looped video clips, hook punch,
handwriting-style text reveal in the lower area) -> ffmpeg encodes MP4 with the voice.
Arabic is shaped by Pillow's raqm layout (needs libraqm, bundled in Pillow wheels)."""
import argparse, asyncio, json, math, os, subprocess, sys, tempfile
from PIL import Image, ImageDraw, ImageFont, ImageFilter

ROOT = os.path.dirname(os.path.abspath(__file__))
W, H, FPS = 1080, 1920, 30
VOICES = {"ar": ["ar-EG-SalmaNeural", "ar-EG-ShakirNeural"], "en": ["en-US-AndrewNeural", "en-US-GuyNeural"]}
FONT_DIR = os.path.join(ROOT, "assets", "fonts")
MEDIA_DIR = os.path.join(ROOT, "assets", "media")
GOLD, WHITE = (255, 214, 64), (255, 255, 255)
TEXT_BOTTOM = int(H * 0.84)   # text lives in the lower area, above the Shorts UI
MARGIN = 80

def font(lang, role, size):
    if lang == "ar":
        f = ImageFont.truetype(os.path.join(FONT_DIR, "ArefRuqaa-Bold.ttf" if role == "title" else "Tajawal-Bold.ttf"), size)
    elif role == "title":
        f = ImageFont.truetype(os.path.join(FONT_DIR, "Caveat.ttf"), int(size * 1.15))
        try: f.set_variation_by_name("Bold")
        except Exception: pass
    else:
        f = ImageFont.truetype(os.path.join(FONT_DIR, "Poppins-Bold.ttf"), int(size * 0.92))
    return f

def tkw(lang):
    return {"direction": "rtl", "language": "ar"} if lang == "ar" else {"language": "en"}

def wrap(text, f, lang, maxw):
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if f.getlength(t, **tkw(lang)) <= maxw or not cur: cur = t
        else: lines.append(cur); cur = w
    if cur: lines.append(cur)
    return lines

def ease(x): x = max(0.0, min(1.0, x)); return 1 - (1 - x) ** 3

# ---------- voice ----------
async def _tts(text, voices, path):
    """Free Microsoft Edge voices, no key. Retries, then falls back to the next voice."""
    import edge_tts
    for voice in voices:
        for attempt in range(3):
            try:
                await edge_tts.Communicate(text, voice).save(path)
                if os.path.getsize(path) > 500: return
            except Exception as e:
                last = e
            await asyncio.sleep(1.5)
    raise RuntimeError(f"TTS failed for: {text[:40]}")

def duration(path):
    out = subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path])
    return float(out.decode().strip())

# ---------- backgrounds ----------
class Background:
    """Photo with Ken Burns, or video clip looped. Always cover-crops to 1080x1920."""
    def __init__(self, m, dur, tmp, seed):
        self.kind, self.dur, self.seed = m["kind"], dur, seed
        path = os.path.join(MEDIA_DIR, m["file"])
        if self.kind == "image":
            im = Image.open(path).convert("RGB")
            if max(im.size) > 3000:
                k = 3000 / max(im.size); im = im.resize((int(im.width * k), int(im.height * k)), Image.LANCZOS)
            self.im = im
        else:
            self.frames = []
            d = os.path.join(tmp, f"v{seed}"); os.makedirs(d)
            ss = m.get("start", 0)
            clip = min(m.get("max_seconds", 30), dur)
            subprocess.check_call(["ffmpeg", "-v", "error", "-ss", str(ss), "-t", str(clip), "-i", path, "-an",
                "-vf", (m["pre_crop"] + "," if m.get("pre_crop") else "") + f"fps={FPS},scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}",
                "-q:v", "3", os.path.join(d, "%05d.jpg")])
            self.files = sorted(os.path.join(d, x) for x in os.listdir(d))

    def frame(self, t, punch=0.0):
        if self.kind == "image":
            p = t / max(self.dur, 0.1)
            zoom = 1.0 + 0.16 * p + 0.25 * punch
            ch0 = min(self.im.height, self.im.width * H / W)   # largest 9:16 crop that fits
            cw0 = ch0 * W / H
            cw, ch = cw0 / zoom, ch0 / zoom
            dirx = -1 if self.seed % 2 else 1
            cx = self.im.width / 2 + dirx * (p - 0.5) * (self.im.width - cw) * 0.35
            cy = self.im.height / 2 + (0.5 - p) * (self.im.height - ch) * 0.2
            box = (cx - cw / 2, cy - ch / 2, cx + cw / 2, cy + ch / 2)
            return self.im.resize((W, H), Image.BILINEAR, box=box)
        i = int(t * FPS) % len(self.files) if len(self.files) else 0
        # ping-pong loop avoids a jump cut when the clip is shorter than the scene
        n = len(self.files); k = int(t * FPS) % (2 * n - 2 if n > 1 else 1)
        i = k if k < n else 2 * n - 2 - k
        im = Image.open(self.files[i]).convert("RGB")
        if punch > 0:
            z = 1 + 0.25 * punch; cw, ch = W / z, H / z
            im = im.resize((W, H), Image.BILINEAR, box=((W - cw) / 2, (H - ch) / 2, (W + cw) / 2, (H + ch) / 2))
        return im

# ---------- text ----------
def scrim():
    a = Image.new("L", (1, H))
    for y in range(H):
        t = max(0.0, (y - H * 0.40) / (H * 0.60))
        a.putpixel((0, y), int(215 * t ** 1.2))
    a = a.resize((W, H))
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0)); layer.putalpha(a)
    return layer
SCRIM = None

class TextBlock:
    """Lines drawn one by one with a wipe plus a glowing pen dot at the leading edge."""
    def __init__(self, text, lang, role, size, color, label=None):
        self.lang = lang
        self.f = font(lang, role, size)
        self.lines = wrap(text, self.f, lang, W - 2 * MARGIN)
        self.lh = int(size * (1.45 if lang == "ar" else 1.3))
        self.h = self.lh * len(self.lines)
        self.top = TEXT_BOTTOM - self.h
        self.color = color
        self.sizes = []
        self.layers = []
        for i, ln in enumerate(self.lines):
            lay = Image.new("RGBA", (W, self.lh + 40), (0, 0, 0, 0))
            d = ImageDraw.Draw(lay)
            tw = self.f.getlength(ln, **tkw(lang))
            x = (W - tw) / 2
            d.text((x, 10), ln, font=self.f, fill=color + (255,), stroke_width=max(4, size // 14),
                   stroke_fill=(0, 0, 0, 255), **tkw(lang))
            self.layers.append(lay); self.sizes.append((x, tw))

    def draw(self, canvas, t, start=0.2, reveal=1.4, fade_out_at=None, dur=None):
        """t = seconds into scene. Reveal time split across lines by length."""
        total = sum(s[1] for s in self.sizes) or 1
        t0 = start
        rtl = self.lang == "ar"
        glow = None
        alpha_mul = 1.0
        if fade_out_at is not None and t > fade_out_at:
            alpha_mul = max(0.0, 1 - (t - fade_out_at) / 0.25)
        for i, lay in enumerate(self.layers):
            share = reveal * self.sizes[i][1] / total
            p = ease((t - t0) / share) if share > 0 else 1
            t0 += share
            if p <= 0: continue
            x, tw = self.sizes[i]
            if p < 1:
                edge = (x + tw) - p * tw - 18 if rtl else x + p * tw + 18
                m = Image.new("L", lay.size, 0)
                ImageDraw.Draw(m).rectangle(((edge, 0, W, lay.height) if rtl else (0, 0, edge, lay.height)), fill=255)
                a = Image.composite(lay.getchannel("A"), Image.new("L", lay.size, 0), m)
                part = lay.copy(); part.putalpha(a)
                glow = (edge, self.top + i * self.lh + self.lh * 0.55)
            else:
                part = lay.copy()
            if alpha_mul < 1:
                part.putalpha(part.getchannel("A").point(lambda v: int(v * alpha_mul)))
            canvas.alpha_composite(part, (0, self.top + i * self.lh - 10))
        if glow and alpha_mul == 1.0:
            g = Image.new("RGBA", (160, 160), (0, 0, 0, 0)); gd = ImageDraw.Draw(g)
            for r, a in ((70, 40), (46, 90), (26, 170), (12, 255)):
                gd.ellipse((80 - r, 80 - r, 80 + r, 80 + r), fill=(255, 190, 60, a))
            canvas.alpha_composite(g, (int(glow[0] - 80), int(glow[1] - 80)))

def pill(canvas, text, lang):
    f = font(lang, "body", 44)
    tw = f.getlength(text, **tkw(lang))
    pw, ph = int(tw + 70), 86
    x, y = W - MARGIN - pw, int(H * 0.09)
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(lay)
    d.rounded_rectangle((x, y, x + pw, y + ph), 43, fill=(230, 30, 60, 235))
    d.text((x + 35, y + 17), text, font=f, fill=WHITE + (255,), **tkw(lang))
    canvas.alpha_composite(lay)

# ---------- build ----------
def build(fact, data, lang, hook_type, out):
    global SCRIM
    SCRIM = scrim()
    hook_type = hook_type or fact["default_hook"]
    hook = fact["hooks"][hook_type][lang]
    cat = data["categories"][fact["category"]][lang]
    outro_txt = data["channel"]["cta"][lang]
    src_label = ("المصدر: " if lang == "ar" else "Source: ") + fact["source"]["name"].split(":")[0]
    narr = [("hook", hook)] + [("fact", l) for l in fact["lines"][lang]] + [("outro", outro_txt)]
    tmp = tempfile.mkdtemp(prefix="wfs_")
    scenes, t0 = [], 0.0
    for i, (kind, text) in enumerate(narr):
        cache = os.path.join(ROOT, "out", "cache", f"{fact['id']}_{lang}"); os.makedirs(cache, exist_ok=True)
        mp3 = os.path.join(cache, f"a{i}_{abs(hash(text)) % 10**8 if False else __import__('hashlib').md5(text.encode()).hexdigest()[:8]}.mp3")
        if not os.path.exists(mp3): asyncio.run(_tts(text, VOICES[lang], mp3))
        d = duration(mp3)
        dur = max(d + (0.35 if kind != "hook" else 0.45), 2.4)
        scenes.append(dict(kind=kind, text=text, mp3=mp3, dur=dur, t0=t0)); t0 += dur
    total = t0
    media = fact["media"]
    for i, s in enumerate(scenes):
        m = media[i % len(media)] if s["kind"] != "outro" else media[0]
        s["bg"] = Background(m, s["dur"], tmp, i)
        if s["kind"] == "hook":
            s["tb"] = TextBlock(s["text"], lang, "title", 112 if lang == "ar" else 108, GOLD)
        elif s["kind"] == "fact":
            s["tb"] = TextBlock(s["text"], lang, "body", 58, WHITE)
        else:
            s["tb"] = TextBlock(s["text"], lang, "body", 54, WHITE)
            s["src"] = TextBlock(src_label, lang, "body", 40, GOLD)
            s["src"].top = s["tb"].top - s["src"].h - 24
    # audio: pad each clip to its scene length, concat
    ins, filt = [], []
    for i, s in enumerate(scenes):
        ins += ["-i", s["mp3"]]
        filt.append(f"[{i}:a]aresample=44100,apad=whole_dur={s['dur']:.3f}[a{i}]")
    fc = ";".join(filt) + ";" + "".join(f"[a{i}]" for i in range(len(scenes))) + f"concat=n={len(scenes)}:v=0:a=1[a]"
    wav = os.path.join(tmp, "voice.m4a")
    subprocess.check_call(["ffmpeg", "-v", "error", "-y"] + ins + ["-filter_complex", fc, "-map", "[a]", "-c:a", "aac", "-b:a", "160k", wav])
    # video frames piped to ffmpeg
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
        "-i", "-", "-i", wav, "-c:v", "libx264", "-preset", "veryfast", "-crf", "24", "-pix_fmt", "yuv420p",
        "-c:a", "copy", "-movflags", "+faststart", "-shortest", out], stdin=subprocess.PIPE)
    nframes = int(total * FPS)
    for n in range(nframes):
        t = n / FPS
        s = next(x for x in reversed(scenes) if t >= x["t0"] - 1e-9)
        ts = t - s["t0"]
        punch = ease(1 - ts / 0.35) if s["kind"] == "hook" and ts < 0.35 else 0.0
        frame = s["bg"].frame(ts, punch).convert("RGBA")
        frame.alpha_composite(SCRIM)
        if s["kind"] == "hook":
            pill(frame, cat, lang)
            s["tb"].draw(frame, ts, start=0.12, reveal=0.9)
            if ts < 0.12:  # flash on the very first frames grabs the eye
                fl = Image.new("RGBA", (W, H), (255, 255, 255, int(200 * (1 - ts / 0.12)))); frame.alpha_composite(fl)
        elif s["kind"] == "fact":
            s["tb"].draw(frame, ts, start=0.15, reveal=min(1.6, s["dur"] * 0.55))
        else:
            s["src"].draw(frame, ts, start=0.1, reveal=0.8)
            s["tb"].draw(frame, ts, start=0.8, reveal=1.0)
        if ts < 0.12 and s["kind"] != "hook":
            frame = Image.blend(Image.new("RGBA", (W, H), (0, 0, 0, 255)), frame, 0.4 + 0.6 * ts / 0.12)
        enc.stdin.write(frame.convert("RGB").tobytes())
    enc.stdin.close(); enc.wait()
    print(f"wrote {out} ({total:.1f}s, hook={hook_type}, lang={lang})")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("fact_id")
    ap.add_argument("--lang", choices=["en", "ar"], default="en")
    ap.add_argument("--hook", help="question | number | contradiction (default: the fact's default_hook)")
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    data = json.load(open(os.path.join(ROOT, "data", "facts.json"), encoding="utf-8"))
    fact = next((f for f in data["facts"] if f["id"] == a.fact_id), None)
    if not fact: sys.exit("unknown fact id; options: " + ", ".join(f["id"] for f in data["facts"]))
    if a.hook and a.hook not in fact["hooks"]: sys.exit("hook not defined for this fact: " + ", ".join(fact["hooks"]))
    os.makedirs(os.path.join(ROOT, "out"), exist_ok=True)
    build(fact, data, a.lang, a.hook, a.out or os.path.join(ROOT, "out", f"{fact['id']}_{a.lang}.mp4"))

if __name__ == "__main__":
    main()
