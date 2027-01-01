import os
import subprocess
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
import imageio_ffmpeg

BASE = Path(r".")
SOURCE = BASE / "source" / "source.mp4"
ASSETS = BASE / "assets"
OUTPUT = BASE / "output" / "jeju_0790_shorts.mp4"
ASSETS.mkdir(parents=True, exist_ok=True)
OUTPUT.parent.mkdir(parents=True, exist_ok=True)

FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
FONT_BOLD = r"C:\Windows\Fonts\malgunbd.ttf"
FONT_REG = r"C:\Windows\Fonts\malgun.ttf"

W, H = 1080, 1920

# Carefully selected highlight clips from source.ko.srt (total ~56.4s)
CLIPS = [
    {
        "name": "clip1_hook",
        "start": 8.4,
        "end": 16.2,
        "tag": "충격 가격 공개",
        "line1": "대지 50평 제주 단독주택이",
        "line2": "1억이 채 안 된다고?!",
    },
    {
        "name": "clip2_spec",
        "start": 87.2,
        "end": 100.5,
        "tag": "드론 뷰 · 매물 스펙",
        "line1": "대지 50평 · 복층 단독주택",
        "line2": "방 2개 · 화장실 1 · 거실 · 주방",
    },
    {
        "name": "clip3_loc",
        "start": 121.0,
        "end": 130.2,
        "tag": "초특급 입지",
        "line1": "제주 영어교육도시 차량 2분!",
        "line2": "도로 상태 양호 · 시내/모슬포 쾌속 이동",
    },
    {
        "name": "clip4_deck",
        "start": 166.0,
        "end": 175.8,
        "tag": "나만의 힐링 공간",
        "line1": "티타임 즐기는 데크 정자 & 텃밭",
        "line2": "주차 공간까지 완벽 구비",
    },
    {
        "name": "clip5_verdict",
        "start": 195.8,
        "end": 204.8,
        "tag": "김소장 강력 추천",
        "line1": "제주 세컨하우스 끝판왕",
        "line2": "이 가격·이 입지는 제주 전역 유일!",
    },
    {
        "name": "clip6_interior1",
        "start": 334.0,
        "end": 337.8,
        "tag": "내부 미리보기",
        "line1": "채광 좋은 남향 거실 & 복층 구조",
        "line2": "실사용 면적 약 20평",
    },
    {
        "name": "clip7_interior2",
        "start": 365.0,
        "end": 368.5,
        "tag": "매물 문의 안내",
        "line1": "매매가 파격 9,900만원!",
        "line2": "풀영상은 '제주부동산 25시' 채널에서",
    },
]


def draw_centered_text(draw, text, y, font, fill, stroke_width=0, stroke_fill=(0, 0, 0, 255)):
    bbox = draw.textbbox((0, 0), text, font=font, stroke_width=stroke_width)
    tw = bbox[2] - bbox[0]
    x = (W - tw) // 2
    draw.text((x, y), text, font=font, fill=fill, stroke_width=stroke_width, stroke_fill=stroke_fill)
    return bbox[3] - bbox[1]


def make_static_overlay():
    """Create the persistent top header & bottom spec/CTA card overlay (1080x1920 RGBA)."""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Subtle top & bottom dark gradient scrims for readability
    for y in range(0, 520):
        alpha = int(205 * (1 - (y / 520) ** 1.8))
        draw.line([(0, y), (W, y)], fill=(10, 14, 24, alpha))
    for y in range(1130, H):
        alpha = int(215 * ((y - 1130) / (H - 1130)) ** 0.7)
        draw.line([(0, y), (W, y)], fill=(10, 14, 24, alpha))

    # Top badge pill
    f_badge = ImageFont.truetype(FONT_BOLD, 34)
    badge_text = "제주부동산 25시  |  매물번호 0790"
    bb = draw.textbbox((0, 0), badge_text, font=f_badge)
    bw = bb[2] - bb[0] + 64
    bh = 62
    bx0 = (W - bw) // 2
    by0 = 135
    draw.rounded_rectangle([bx0, by0, bx0 + bw, by0 + bh], radius=31, fill=(255, 204, 0, 245))
    draw.text((bx0 + 32, by0 + 10), badge_text, font=f_badge, fill=(18, 20, 26, 255))

    # Main Hook Headline (2 bold lines)
    f_title = ImageFont.truetype(FONT_BOLD, 74)
    draw_centered_text(draw, "원룸보다 저렴한", 225, f_title, (255, 255, 255, 255), stroke_width=4, stroke_fill=(0, 0, 0, 220))
    draw_centered_text(draw, "제주 50평 단독주택?!", 318, f_title, (255, 224, 66, 255), stroke_width=4, stroke_fill=(0, 0, 0, 220))

    # Sub price pill right above video
    f_sub = ImageFont.truetype(FONT_BOLD, 38)
    sub_text = "매매가 9,900만원  ·  영어교육도시 2분"
    sb = draw.textbbox((0, 0), sub_text, font=f_sub)
    sw = sb[2] - sb[0] + 56
    sh = 62
    sx0 = (W - sw) // 2
    sy0 = 425
    draw.rounded_rectangle([sx0, sy0, sx0 + sw, sy0 + sh], radius=16, fill=(220, 38, 38, 235))
    draw.text((sx0 + 28, sy0 + 8), sub_text, font=f_sub, fill=(255, 255, 255, 255))

    # Video frame border (video sits at y=520..1128, 1080x608)
    draw.rectangle([0, 516, W, 520], fill=(255, 204, 0, 200))
    draw.rectangle([0, 1128, W, 1132], fill=(255, 204, 0, 200))

    # Bottom persistent spec + contact card (above YouTube Shorts UI safe zone, y=1470..1670)
    card_x0, card_y0, card_x1, card_y1 = 60, 1475, W - 60, 1665
    draw.rounded_rectangle([card_x0, card_y0, card_x1, card_y1], radius=24, fill=(18, 24, 38, 220), outline=(255, 255, 255, 65), width=2)

    f_spec = ImageFont.truetype(FONT_BOLD, 34)
    f_cta = ImageFont.truetype(FONT_REG, 30)
    draw_centered_text(draw, "대지 50평  |  실사용 20평(복층)  |  방2 · 화1 · 남향", card_y0 + 34, f_spec, (240, 246, 255, 255))
    draw_centered_text(draw, "문의: 제주부동산 25시 김종욱 소장  010-4904-7776", card_y0 + 104, f_cta, (255, 218, 90, 255))

    path = ASSETS / "static_overlay.png"
    img.save(path)
    return path


def make_clip_caption_png(clip, idx):
    """Create a dynamic highlight card PNG for each clip (placed at y=1180..1430)."""
    img = Image.new("RGBA", (W, 270), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Tag pill (strip emoji if malgun doesn't render color emoji well -> use clean Korean prefix)
    clean_tag = clip["tag"].encode("utf-8").decode("utf-8")
    # Remove non-BMP emojis so Malgun Gothic never renders tofu boxes
    clean_tag = "".join(ch for ch in clean_tag if ord(ch) < 0x10000 and ch not in "✅✨").strip()

    f_tag = ImageFont.truetype(FONT_BOLD, 32)
    tb = draw.textbbox((0, 0), clean_tag, font=f_tag)
    tw = tb[2] - tb[0] + 48
    tx0 = (W - tw) // 2
    draw.rounded_rectangle([tx0, 10, tx0 + tw, 64], radius=27, fill=(37, 99, 235, 235))
    draw.text((tx0 + 24, 16), clean_tag, font=f_tag, fill=(255, 255, 255, 255))

    # Main 2-line dynamic caption
    f_l1 = ImageFont.truetype(FONT_BOLD, 54)
    f_l2 = ImageFont.truetype(FONT_BOLD, 46)
    draw_centered_text(draw, clip["line1"], 88, f_l1, (255, 255, 255, 255), stroke_width=3, stroke_fill=(0, 0, 0, 230))
    draw_centered_text(draw, clip["line2"], 166, f_l2, (255, 224, 66, 255), stroke_width=3, stroke_fill=(0, 0, 0, 230))

    path = ASSETS / f"cap_{idx}.png"
    img.save(path)
    return path


def main():
    static_png = make_static_overlay()
    cap_pngs = [make_clip_caption_png(c, i) for i, c in enumerate(CLIPS)]

    # Fast input-seeking (-ss before -i) per clip so ffmpeg doesn't decode the whole 7m file 7x
    inputs = []
    for c in CLIPS:
        dur = c["end"] - c["start"]
        inputs += ["-ss", f"{c['start']:.3f}", "-t", f"{dur:.3f}", "-i", str(SOURCE)]

    static_idx = len(CLIPS)
    inputs += ["-i", str(static_png)]
    cap_start_idx = static_idx + 1
    for p in cap_pngs:
        inputs += ["-i", str(p)]

    fc = []
    t_cursor = 0.0
    v_labels = []
    a_labels = []
    cap_windows = []

    for i, c in enumerate(CLIPS):
        dur = c["end"] - c["start"]
        fade = 0.08
        fc.append(f"[{i}:v]fps=30,setsar=1,setpts=PTS-STARTPTS[v{i}]")
        fc.append(
            f"[{i}:a]asetpts=PTS-STARTPTS,"
            f"afade=t=in:st=0:d={fade},afade=t=out:st={max(0, dur - fade):.3f}:d={fade}[a{i}]"
        )
        v_labels.append(f"[v{i}]")
        a_labels.append(f"[a{i}]")
        cap_windows.append((i, t_cursor, t_cursor + dur))
        t_cursor += dur

    n = len(CLIPS)
    fc.append(f"{''.join(v_labels)}concat=n={n}:v=1:a=0[vcat]")
    fc.append(f"{''.join(a_labels)}concat=n={n}:v=0:a=1[acat]")

    # Split concatenated video into blurred background & crisp 16:9 foreground
    fc.append("[vcat]split=2[vbg_in][vfg_in]")
    fc.append(
        "[vbg_in]scale=270:480:force_original_aspect_ratio=increase,"
        "crop=270:480,boxblur=10:2,scale=1080:1920:flags=bilinear,eq=brightness=-0.22:saturation=0.8[bg]"
    )
    fc.append("[vfg_in]scale=1080:608:flags=lanczos[fg]")
    fc.append("[bg][fg]overlay=0:520[comp0]")
    fc.append(f"[comp0][{static_idx}:v]overlay=0:0[comp1]")

    # Overlay each clip's dynamic caption card in its time window
    prev = "comp1"
    for i, t0, t1 in cap_windows:
        in_idx = cap_start_idx + i
        nxt = "vfinal" if i == n - 1 else f"cap_out_{i}"
        fc.append(
            f"[{prev}][{in_idx}:v]overlay=0:1185:enable='between(t,{t0:.3f},{t1:.3f})'[{nxt}]"
        )
        prev = nxt

    # Audio loudness normalization for crisp mobile playback
    fc.append("[acat]loudnorm=I=-16:TP=-1.5:LRA=11[afinal]")

    filter_complex = ";\n".join(fc)

    cmd = [
        FFMPEG,
        "-y",
        *inputs,
        "-filter_complex", filter_complex,
        "-map", "[vfinal]",
        "-map", "[afinal]",
        "-c:v", "libx264",
        "-preset", "fast",
        "-crf", "20",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "192k",
        "-movflags", "+faststart",
        str(OUTPUT),
    ]

    print(f"Total target duration: {t_cursor:.2f}s")
    print("Rendering Shorts video...")
    res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if res.returncode != 0:
        print("FFMPEG ERROR:\n", res.stderr[-2500:])
        raise SystemExit(res.returncode)
    print(f"SUCCESS: {OUTPUT} ({OUTPUT.stat().st_size / (1024*1024):.2f} MB)")


if __name__ == "__main__":
    main()
