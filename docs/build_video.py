#!/usr/bin/env python3
"""Build the Tavern Tab demo video from the live-realm screenshots.

Renders 1920x1080 slides (title card, five live screenshots, closing card),
narrates each one with edge-tts, concatenates the scenes and lays a quiet
jazz bed under it. Everything is deterministic and re-runnable.

    python3 docs/build_video.py
"""
import asyncio
import json
import os
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = os.path.dirname(os.path.abspath(__file__))
SHOTS = os.path.join(ROOT, "screenshots")
BUILD = os.path.join(ROOT, "build")
OUT = os.path.join(ROOT, "tavern-tab-demo.mp4")
BGM = os.path.join(ROOT, "tavern-jazz-bgm.mp3")

W, H = 1920, 1080
BG = (13, 16, 22)
PANEL = (22, 27, 35)
AMBER = (240, 179, 84)
CREAM = (243, 238, 228)
MUTED = (154, 163, 175)

FONT_DIR = "/usr/share/fonts/truetype/liberation"
F_TITLE = os.path.join(FONT_DIR, "LiberationSans-Bold.ttf")
F_REG = os.path.join(FONT_DIR, "LiberationSans-Regular.ttf")
F_MONO = os.path.join(FONT_DIR, "LiberationMono-Regular.ttf")

VOICE = "en-US-AndrewNeural"
GAP = 0.75  # silence after each narration line
LEAD = 0.45  # silence before it

SCENES = [
    {
        "kind": "title",
        "kicker": "GNO.LAND  ·  ONYX TESTNET",
        "title": "Tavern Tab",
        "subtitle": "Shared tabs for the crew, settled in GNOT",
        "caption": "A realm where friends log a shared bill and the chain says who pays whom",
        "narration": (
            "Splitting a bill with friends shouldn't need a spreadsheet, a group chat and "
            "somebody's memory. Tavern Tab is a shared tab that lives on Gno.land. Open a tab, "
            "log what you paid, and let the chain work out who owes whom."
        ),
    },
    {
        "kind": "shot",
        "image": "01-index.png",
        "label": "The tavern floor",
        "caption": "Live on Onyx: one tab running, one closed, 81 GNOT logged — no mock data",
        "narration": (
            "This is the live realm, not a mock-up. One tab is still running, one is already "
            "closed, five rounds and eighty-one GNOT have been logged. Every row came from a "
            "real transaction on the Onyx testnet."
        ),
    },
    {
        "kind": "shot",
        "image": "02-tab-open.png",
        "label": "One tab, one truth",
        "caption": "Paid, share and current position — the same numbers for everyone at the table",
        "narration": (
            "Everyone at the table sees the same bill: what they paid, their share of every "
            "round, the settlements already made, and where they stand right now. Shares are "
            "frozen when a round is added, so whoever joins later never inherits an older bill. "
            "Then the realm answers the only question that matters: who pays whom, and how much."
        ),
    },
    {
        "kind": "shot",
        "image": "03-settle-action.png",
        "label": "Settle in one call",
        "caption": "The payer attaches GNOT; the realm forwards it through the banker",
        "narration": (
            "Settling is one call. The payer attaches the GNOT with send; the realm checks it "
            "against the debt and forwards it to the member they owe through the banker. Gno "
            "has no transferFrom, so the guard is a direct user call plus an origin-send check: "
            "a wrapper realm cannot fake a payment. Partial payments are fine — the tab "
            "recalculates after each one."
        ),
    },
    {
        "kind": "shot",
        "image": "04-source.png",
        "label": "Two on-chain components",
        "caption": "tabkit: pure splitting, netting and settlement math · realm: state and coins",
        "narration": (
            "The application is two on-chain components. Tabkit is a pure Gno package: even "
            "splitting down to the ugnot, netting, and a greedy largest-debtor to "
            "largest-creditor settlement, all covered by tests. The realm keeps state in an AVL "
            "tree and only moves coins. Eighteen tests pass, and the formatter and linter are clean."
        ),
    },
    {
        "kind": "shot",
        "image": "06-tab-closed.png",
        "label": "All square",
        "caption": "When every balance is zero the host closes the tab — the receipt stays",
        "narration": (
            "When every balance is zero, the host closes the tab, and it stays as a receipt: who "
            "paid, what for, and how the night ended."
        ),
    },
    {
        "kind": "closing",
        "kicker": "LIVE NOW",
        "title": "Pull up a stool",
        "subtitle": "onyx.testnets.gno.land/r/g163y8f3th5e6mu04wcp8yfp74xpsscjm3k9nx9m/taverntab/v3",
        "caption": "Open source (MIT) · 18 tests · built for the Gnome Tavern Hackathon",
        "narration": (
            "Tavern Tab is live on the Onyx testnet and open source under the MIT licence. Open "
            "a tab with your friends, and let the chain remember who owes whom."
        ),
    },
]


def font(path, size):
    return ImageFont.truetype(path, size)


def wrap(draw, text, fnt, max_width):
    words = text.split()
    lines, line = [], ""
    for w in words:
        trial = (line + " " + w).strip()
        if draw.textlength(trial, font=fnt) <= max_width:
            line = trial
        else:
            if line:
                lines.append(line)
            line = w
    if line:
        lines.append(line)
    return lines


def base_card():
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    # warm glow behind the card
    glow = Image.new("RGB", (W, H), BG)
    gd = ImageDraw.Draw(glow)
    gd.ellipse([W * 0.1, -H * 0.35, W * 0.9, H * 0.75], fill=(52, 40, 26))
    glow = glow.filter(ImageFilter.GaussianBlur(220))
    img = Image.blend(img, glow, 0.55)
    return img, ImageDraw.Draw(img)


def draw_footer(d, caption):
    fnt = font(F_REG, 30)
    lines = wrap(d, caption, fnt, W - 260)
    y = H - 70 - (len(lines) - 1) * 40
    for ln in lines:
        tw = d.textlength(ln, font=fnt)
        d.text(((W - tw) / 2, y), ln, font=fnt, fill=MUTED)
        y += 40


def build_title(scene):
    img, d = base_card()
    d.rectangle([W / 2 - 60, 250, W / 2 + 60, 258], fill=AMBER)
    kick = font(F_MONO, 28)
    tw = d.textlength(scene["kicker"], font=kick)
    d.text(((W - tw) / 2, 300), scene["kicker"], font=kick, fill=AMBER)

    t = font(F_TITLE, 132)
    tw = d.textlength(scene["title"], font=t)
    d.text(((W - tw) / 2, 360), scene["title"], font=t, fill=CREAM)

    s = font(F_REG, 44)
    tw = d.textlength(scene["subtitle"], font=s)
    d.text(((W - tw) / 2, 540), scene["subtitle"], font=s, fill=(214, 208, 196))

    d.rectangle([W / 2 - 260, 640, W / 2 + 260, 643], fill=(70, 62, 50))
    draw_footer(d, scene["caption"])
    return img


def build_closing(scene):
    img, d = base_card()
    kick = font(F_MONO, 28)
    tw = d.textlength(scene["kicker"], font=kick)
    d.text(((W - tw) / 2, 300), scene["kicker"], font=kick, fill=AMBER)

    t = font(F_TITLE, 96)
    tw = d.textlength(scene["title"], font=t)
    d.text(((W - tw) / 2, 370), scene["title"], font=t, fill=CREAM)

    mono = font(F_MONO, 26)
    url = scene["subtitle"]
    lines = wrap(d, url, mono, W - 320)
    y = 540
    for ln in lines:
        tw = d.textlength(ln, font=mono)
        d.text(((W - tw) / 2, y), ln, font=mono, fill=(198, 205, 214))
        y += 40
    draw_footer(d, scene["caption"])
    return img


def build_shot(scene):
    img, d = base_card()
    shot = Image.open(os.path.join(SHOTS, scene["image"])).convert("RGB")

    # fit the screenshot into the frame
    max_w, max_h = 1660, 830
    scale = min(max_w / shot.width, max_h / shot.height)
    shot = shot.resize((int(shot.width * scale), int(shot.height * scale)), Image.LANCZOS)

    panel_w, panel_h = shot.width + 24, shot.height + 24
    x = (W - panel_w) // 2
    y = 96

    # soft shadow
    shadow = Image.new("RGB", (W, H), BG)
    sd = ImageDraw.Draw(shadow)
    sd.rounded_rectangle([x - 8, y - 4, x + panel_w + 8, y + panel_h + 18], 22, fill=(0, 0, 0))
    shadow = shadow.filter(ImageFilter.GaussianBlur(26))
    img = Image.blend(img, shadow, 0.55)
    d = ImageDraw.Draw(img)

    d.rounded_rectangle([x, y, x + panel_w, y + panel_h], 16, fill=PANEL, outline=(48, 55, 66), width=2)
    img.paste(shot, (x + 12, y + 12))

    label = font(F_MONO, 26)
    d.text((x + 4, y - 46), scene["label"].upper(), font=label, fill=AMBER)

    draw_footer(d, scene["caption"])
    return img


def build_slide(scene, path):
    if scene["kind"] == "title":
        img = build_title(scene)
    elif scene["kind"] == "closing":
        img = build_closing(scene)
    else:
        img = build_shot(scene)
    img.save(path)


async def speak(text, path):
    import edge_tts

    com = edge_tts.Communicate(text, VOICE, rate="+4%", pitch="-2Hz")
    await com.save(path)


def run(cmd):
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def duration_of(path):
    out = subprocess.run(
        ["ffprobe", "-v", "quiet", "-print_format", "json", "-show_format", path],
        check=True, capture_output=True, text=True).stdout
    return float(json.loads(out)["format"]["duration"])


def main():
    os.makedirs(BUILD, exist_ok=True)
    voice_dir = os.path.join(BUILD, "voice")
    os.makedirs(voice_dir, exist_ok=True)

    scenes = []
    total = 0.0
    for i, scene in enumerate(SCENES):
        slide = os.path.join(BUILD, f"slide-{i}.png")
        build_slide(scene, slide)
        voice = os.path.join(voice_dir, f"voice-{i}.mp3")
        asyncio.run(speak(scene["narration"], voice))
        dur = LEAD + duration_of(voice) + GAP
        total += dur
        scenes.append({"scene": scene, "slide": slide, "voice": voice, "dur": dur, "index": i})
        print(f"scene {i}: {dur:.2f}s  {scene.get('label') or scene['kind']}")

    # encode each scene with its narration, then concatenate
    parts = []
    for s in scenes:
        part = os.path.join(BUILD, f"part-{s['index']}.mp4")
        fade_out = max(s["dur"] - 0.35, 0)
        run([
            "ffmpeg", "-y", "-loop", "1", "-framerate", "30", "-i", s["slide"],
            "-i", s["voice"],
            "-filter_complex",
            (f"[0:v]scale={W}:{H},format=yuv420p,"
             f"fade=t=in:st=0:d=0.35,fade=t=out:st={fade_out:.2f}:d=0.35[v];"
             f"[1:a]adelay={int(LEAD * 1000)}|{int(LEAD * 1000)},apad[a]"),
            "-map", "[v]", "-map", "[a]",
            "-t", f"{s['dur']:.3f}", "-r", "30",
            "-c:v", "libx264", "-preset", "medium", "-crf", "20",
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k",
            "-ar", "48000", "-ac", "2", part,
        ])
        parts.append(part)

    listfile = os.path.join(BUILD, "concat.txt")
    with open(listfile, "w") as fh:
        for p in parts:
            fh.write(f"file '{p}'\n")

    silent = os.path.join(BUILD, "video-only.mp4")
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", listfile, "-c", "copy", silent])

    # music bed: loop or trim to the video, duck it well under the voice
    music = os.path.join(BUILD, "music.m4a")
    d = duration_of(silent)
    if os.path.exists(BGM):
        run(["ffmpeg", "-y", "-stream_loop", "-1", "-i", BGM, "-t", f"{d:.2f}",
             "-filter_complex", f"[0:a]volume=0.13,afade=t=in:st=0:d=1.5,afade=t=out:st={max(d-3,0):.2f}:d=3[a]",
             "-map", "[a]", "-c:a", "aac", "-b:a", "160k", music])
    else:
        music = None

    if music:
        run(["ffmpeg", "-y", "-i", silent, "-i", music,
             "-filter_complex", "[0:a][1:a]amix=inputs=2:duration=first:normalize=0[a]",
             "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", OUT])
    else:
        run(["ffmpeg", "-y", "-i", silent, "-c", "copy", OUT])

    print(f"video: {OUT}  {duration_of(OUT):.1f}s  {os.path.getsize(OUT) / 1e6:.1f} MB")


if __name__ == "__main__":
    sys.exit(main())
