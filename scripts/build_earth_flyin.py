import math
import subprocess
import wave
from pathlib import Path
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter
import imageio_ffmpeg

BASE = Path(r".")
ASSETS = BASE / "assets"
OUT = BASE / "output"
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
FONT_BOLD = r"C:\Windows\Fonts\malgunbd.ttf"

W, H = 1920, 1080
FPS = 30
DUR = 7.0
TOTAL_FRAMES = int(DUR * FPS)  # 210 frames


def extract_jeju_earth_frame() -> np.ndarray:
    """Extract crisp 1920x1080 Google Earth Jeju Island frame from our WebGL recording."""
    raw_webm = ASSETS / "earth_flyin_raw.webm"
    out_jpg = ASSETS / "earth_jeju_1080p.jpg"
    subprocess.run([
        FFMPEG, "-y", "-ss", "0.5", "-i", str(raw_webm),
        "-frames:v", "1", "-vf", "scale=1920:1080", "-update", "1", str(out_jpg)
    ], capture_output=True, check=True)
    return cv2.cvtColor(np.array(Image.open(out_jpg).convert("RGB")), cv2.COLOR_RGB2BGR)


def load_clean_parcel_aerial() -> np.ndarray:
    """Load privacy-safe 1920x1080 satellite aerial of the exact 4 parcels (ZERO 지번/road names)."""
    sat_path = ASSETS / "satellite_clean.png"
    src = Image.open(sat_path).convert("RGB")
    # Clean 16:9 crop centered on the 4 parcels ([상세지번 비공개 - 4필지]), zero UI, zero road names
    cropped = src.crop((512, 260, 1152, 620)).resize((W, H), Image.Resampling.LANCZOS)
    return cv2.cvtColor(np.array(cropped), cv2.COLOR_RGB2BGR)


def make_parcel_glow_overlay() -> np.ndarray:
    """Render glowing neon yellow/red 4-parcel boundary (BGRA) for lock-on animation."""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    raw_poly = [
        (718, 492), (745, 456), (825, 444), (890, 466),
        (908, 520), (865, 578), (775, 572), (728, 535),
    ]
    poly = [((x - 512) * 3, (y - 260) * 3) for (x, y) in raw_poly]

    # Outer soft glow layer
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.polygon(poly, fill=(255, 200, 0, 85))
    gd.line(poly + [poly[0]], fill=(255, 230, 60, 255), width=18, joint="curve")
    glow = glow.filter(ImageFilter.GaussianBlur(radius=14))

    # Crisp inner highlight stroke
    draw.polygon(poly, fill=(255, 210, 0, 52))
    draw.line(poly + [poly[0]], fill=(255, 72, 42, 255), width=7, joint="curve")
    draw.line(poly + [poly[0]], fill=(255, 238, 110, 255), width=3, joint="curve")

    combined = Image.alpha_composite(glow, img)
    return cv2.cvtColor(np.array(combined), cv2.COLOR_RGBA2BGRA)


def make_lockon_badge() -> np.ndarray:
    """Sleek broadcast badge: 서귀포시 대정읍 동일리 · 총 2,081평 (ZERO exact 지번!)."""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    f_tag = ImageFont.truetype(FONT_BOLD, 28)
    f_main = ImageFont.truetype(FONT_BOLD, 48)
    f_sub = ImageFont.truetype(FONT_BOLD, 30)

    t_tag = "매물 위치 (상세지번 비공개)"
    t_main = "서귀포시 대정읍 동일리"
    t_sub = "총 2,081평 (전 + 임야 · 4필지)  |  매매가 2억 8,000만원"

    w_m = draw.textbbox((0, 0), t_main, font=f_main)[2]
    w_s = draw.textbbox((0, 0), t_sub, font=f_sub)[2]
    bw = max(w_m, w_s) + 72
    bx0 = (W - bw) // 2
    by0 = 760
    bh = 195

    draw.rounded_rectangle([bx0, by0, bx0 + bw, by0 + bh], radius=22, fill=(10, 16, 28, 228), outline=(255, 204, 0, 240), width=3)

    # Top pill inside card
    tw = draw.textbbox((0, 0), t_tag, font=f_tag)[2] + 36
    draw.rounded_rectangle([(W - tw) // 2, by0 - 24, (W + tw) // 2, by0 + 22], radius=22, fill=(220, 38, 38, 245))
    draw.text(((W - tw) // 2 + 18, by0 - 18), t_tag, font=f_tag, fill=(255, 255, 255, 255))

    draw.text(((W - w_m) // 2, by0 + 38), t_main, font=f_main, fill=(255, 255, 255, 255))
    draw.text(((W - w_s) // 2, by0 + 114), t_sub, font=f_sub, fill=(255, 224, 66, 255))

    return cv2.cvtColor(np.array(img), cv2.COLOR_RGBA2BGRA)


def alpha_blend(bg_bgr: np.ndarray, ov_bgra: np.ndarray, opacity: float) -> np.ndarray:
    if opacity <= 0.001:
        return bg_bgr
    a = (ov_bgra[:, :, 3:4].astype(np.float32) / 255.0) * opacity
    out = bg_bgr.astype(np.float32) * (1.0 - a) + ov_bgra[:, :, :3].astype(np.float32) * a
    return np.clip(out, 0, 255).astype(np.uint8)


def zoom_crop(img: np.ndarray, zoom: float, cx: float, cy: float, tilt: float = 0.0) -> np.ndarray:
    """Zoom toward normalized center (cx, cy) with optional subtle 3D perspective pitch tilt."""
    h, w = img.shape[:2]
    nw = w / zoom
    nh = h / zoom
    x0 = max(0.0, min(w - nw, cx * w - nw / 2.0))
    y0 = max(0.0, min(h - nh, cy * h - nh / 2.0))
    M = cv2.getAffineTransform(
        np.float32([[x0, y0], [x0 + nw, y0], [x0, y0 + nh]]),
        np.float32([[0, 0], [W, 0], [0, H]])
    )
    frame = cv2.warpAffine(img, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT101)

    if tilt > 0.001:
        # Subtle 3D aerial pitch (trapezoid foreshortening toward horizon)
        inset = int(W * 0.08 * tilt)
        src_pts = np.float32([[0, 0], [W, 0], [W, H], [0, H]])
        dst_pts = np.float32([[inset, 0], [W - inset, 0], [W + inset // 2, H], [-inset // 2, H]])
        P = cv2.getPerspectiveTransform(src_pts, dst_pts)
        frame = cv2.warpPerspective(frame, P, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT101)
    return frame


def synthesize_flyin_sfx() -> Path:
    """Synthesize broadcast-grade Whoosh 3D dive SFX + soft arrival impact chime (7.0s stereo WAV)."""
    sr = 44100
    n = int(sr * DUR)
    t = np.linspace(0, DUR, n, endpoint=False, dtype=np.float32)

    rng = np.random.default_rng(42)
    noise = rng.standard_normal(n).astype(np.float32)

    # 1) Deep cinematic Whoosh peaking at t=3.2s (dive peak!)
    whoosh_env = np.exp(-0.5 * ((t - 3.2) / 1.05) ** 2).astype(np.float32)
    # Moving low-pass via simple multi-band blend (rumble + airy sweep)
    # Simple moving average for deep sub-rumble
    k_low = np.ones(45, dtype=np.float32) / 45.0
    low_noise = np.convolve(noise, k_low, mode="same")
    k_mid = np.ones(9, dtype=np.float32) / 9.0
    mid_noise = np.convolve(noise, k_mid, mode="same")

    # Sweeping sub-bass tone (55Hz -> 125Hz -> 48Hz)
    sub_freq = 55.0 + 70.0 * np.exp(-0.5 * ((t - 3.1) / 0.9) ** 2)
    sub_phase = 2.0 * np.pi * np.cumsum(sub_freq) / sr
    sub_tone = np.sin(sub_phase).astype(np.float32) * whoosh_env * 0.38

    whoosh = (low_noise * 1.4 + mid_noise * 0.35) * whoosh_env * 0.45 + sub_tone

    # 2) Crisp soft lock-on chime + subtle sub-thump at t=4.65s
    t_hit = np.maximum(0.0, t - 4.65)
    hit_mask = (t >= 4.65).astype(np.float32)
    thump = np.sin(2 * np.pi * (95.0 * np.exp(-t_hit * 5.0)) * t_hit) * np.exp(-t_hit * 7.5) * hit_mask * 0.35
    chime = (
        0.16 * np.sin(2 * np.pi * 523.25 * t_hit) +
        0.11 * np.sin(2 * np.pi * 783.99 * t_hit) +
        0.07 * np.sin(2 * np.pi * 1046.50 * t_hit)
    ) * np.exp(-t_hit * 2.6) * hit_mask

    sig = whoosh + thump + chime
    # Gentle stereo width
    left = sig * 0.95
    right = np.roll(sig, 22) * 0.95
    peak = max(float(np.max(np.abs(left))), float(np.max(np.abs(right))), 1e-6)
    scale = 0.72 / peak
    stereo = np.stack([left * scale, right * scale], axis=1)
    pcm = (np.clip(stereo, -1.0, 1.0) * 32767).astype(np.int16)

    wav_path = ASSETS / "earth_flyin_sfx.wav"
    with wave.open(str(wav_path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())
    return wav_path


def main():
    jeju = extract_jeju_earth_frame()
    parcel = load_clean_parcel_aerial()
    glow_ov = make_parcel_glow_overlay()
    badge_ov = make_lockon_badge()
    sfx_wav = synthesize_flyin_sfx()

    # Pipe raw BGR frames directly into FFmpeg H.264 + SFX mux (zero Korean path issues, single pass!)
    final_mp4 = OUT / "0791_earth_flyin.mp4"
    proc = subprocess.Popen([
        FFMPEG, "-y",
        "-f", "rawvideo", "-vcodec", "rawvideo", "-pix_fmt", "bgr24",
        "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
        "-i", str(sfx_wav),
        "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart",
        str(final_mp4)
    ], stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)

    # Southwest Jeju (Daejeong-eup) normalized position on the Google Earth Jeju overview frame:
    # Looking at earth_full_check.jpg: Jeju Island sits around x=0.14..0.22 (wait: in 4x4 grid, each tile is 16:9 -> Jeju is right in the center!
    # Southwest tip of Jeju (Daejeong-eup / Moseulpo) is at cx=0.455, cy=0.615!)
    jeju_cx, jeju_cy = 0.452, 0.618

    for f in range(TOTAL_FRAMES):
        t = f / FPS

        if t < 3.4:
            # Stage 1 (0.0 ~ 3.4s): Google Earth Jeju Island -> exponential 3D dive into Southwest Jeju
            # Smooth ease-in-out acceleration starting at t=0.6s
            p = max(0.0, min(1.0, (t - 0.5) / 2.9))
            ease = p ** 2.6
            zoom = 1.0 * (9.5 ** ease)  # 1.0x -> 9.5x exponential dive!
            tilt = 0.45 * ease
            frame = zoom_crop(jeju, zoom, jeju_cx, jeju_cy, tilt=tilt)

            # Pulsing target beacon on Daejeong-eup during 0.0 ~ 1.6s
            if t < 1.8:
                beacon_alpha = min(1.0, t / 0.4) * max(0.0, 1.0 - max(0.0, t - 1.1) / 0.7)
                bx = int(W * 0.5 + (jeju_cx * W - W * 0.5) * zoom)
                by = int(H * 0.5 + (jeju_cy * H - H * 0.5) * zoom)
                if 0 <= bx < W and 0 <= by < H:
                    pulse_r = int(14 + 28 * ((t * 1.8) % 1.0))
                    overlay_b = frame.copy()
                    cv2.circle(overlay_b, (bx, by), pulse_r, (0, 215, 255), 3, cv2.LINE_AA)
                    cv2.circle(overlay_b, (bx, by), 8, (40, 60, 255), -1, cv2.LINE_AA)
                    frame = cv2.addWeighted(overlay_b, beacon_alpha, frame, 1.0 - beacon_alpha, 0)

            # Subtle motion blur at peak dive speed (t=2.4 ~ 3.4s)
            if t > 2.3:
                blur_amt = int(1 + 14 * ((t - 2.3) / 1.1))
                if blur_amt % 2 == 0:
                    blur_amt += 1
                frame = cv2.GaussianBlur(frame, (blur_amt, blur_amt), 0)

            # Seamless atmospheric cloud/whip cross-dissolve into Stage 2 during t=2.8 ~ 3.4s
            if t > 2.8:
                blend_p = (t - 2.8) / 0.6
                # Stage 2 starts wide (zoom=1.0 -> 1.15) and settles smoothly
                p2 = max(0.0, (t - 2.8) / 4.2)
                z2 = 1.0 + 0.16 * (1.0 - (1.0 - p2) ** 2.2)
                f2 = zoom_crop(parcel, z2, 0.50, 0.52, tilt=0.22 * (1.0 - p2))
                f2 = cv2.GaussianBlur(f2, (11, 11), 0)
                # Subtle bright atmospheric flash right at whip peak
                flash = math.sin(blend_p * math.pi) * 42.0
                frame = np.clip(
                    frame.astype(np.float32) * (1.0 - blend_p) + f2.astype(np.float32) * blend_p + flash,
                    0, 255
                ).astype(np.uint8)
        else:
            # Stage 2 (3.4 ~ 7.0s): High-res aerial arrival & smooth deceleration over the exact 4 parcels!
            p2 = min(1.0, (t - 2.8) / 4.2)
            z2 = 1.0 + 0.16 * (1.0 - (1.0 - p2) ** 2.2)
            tilt2 = 0.22 * max(0.0, 1.0 - p2 * 1.4)
            frame = zoom_crop(parcel, z2, 0.50, 0.52, tilt=tilt2)

            # Motion blur clears out smoothly 3.4 ~ 3.85s
            if t < 3.85:
                b_amt = int(1 + 9 * (1.0 - (t - 3.4) / 0.45))
                if b_amt % 2 == 0:
                    b_amt += 1
                frame = cv2.GaussianBlur(frame, (b_amt, b_amt), 0)

            # Glowing 4-parcel boundary locks on with gentle pulse at t=4.4 ~ 7.0s!
            if t >= 4.35:
                g_in = min(1.0, (t - 4.35) / 0.55)
                pulse = 0.82 + 0.18 * math.sin((t - 4.35) * 5.0)
                g_scaled = zoom_crop(glow_ov, z2, 0.50, 0.52, tilt=tilt2)
                frame = alpha_blend(frame, g_scaled, g_in * pulse)

            # Sleek region/area badge pops in at t=4.65 ~ 7.0s!
            if t >= 4.65:
                b_in = min(1.0, (t - 4.65) / 0.45)
                frame = alpha_blend(frame, badge_ov, b_in)

        proc.stdin.write(frame.tobytes())

    proc.stdin.close()
    proc.wait()
    if proc.returncode != 0:
        raise SystemExit(proc.returncode)
    print(f"EARTH FLY-IN DONE: {final_mp4} ({final_mp4.stat().st_size / (1024*1024):.2f} MB)")

    # Generate 6-frame verification strip
    strip = OUT / "0791_earth_flyin_preview.jpg"
    subprocess.run([
        FFMPEG, "-y", "-i", str(final_mp4),
        "-vf", "select='eq(n,10)+eq(n,55)+eq(n,85)+eq(n,110)+eq(n,145)+eq(n,190)',scale=480:-1,tile=3x2",
        "-vsync", "vfr", "-frames:v", "1", "-update", "1", str(strip)
    ], capture_output=True)
    print(f"PREVIEW STRIP: {strip}")


if __name__ == "__main__":
    main()
