import json
import subprocess
from pathlib import Path
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import imageio_ffmpeg

BASE = Path(r".")
ASSETS = BASE / "assets"
OUT = BASE / "output"
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
FONT_BOLD = r"C:\Windows\Fonts\malgunbd.ttf"
FONT_REG = r"C:\Windows\Fonts\malgun.ttf"

MAIN_CLIP = r"./input/main_clip.mp4"
DRONE_CLIP = r"./input/drone_clip.mp4"
ENH_AUDIO = ASSETS / "0791_voice_enhanced_adobe.mp3"
BGM_PATH = ASSETS / "bgm_warm.wav"
EARTH_CUT = OUT / "0791_earth_flyin.mp4"
MAP_PNG = ASSETS / "map_card_1920x1080.png"
BRIDGE_PNG = ASSETS / "fast_bridge.png"

PLAN = json.loads((BASE / "edit_plan.json").read_text(encoding="utf-8"))

# ============================================================
# 1) BALANCE JUMP-CUT TIMELINE (removes ~61s of stumbles, pauses & repetition)
#    Each entry: (src_start, src_end, phase)
#    phase: "open" (Director Kim face -> 10yr retouch!) or "field"
# ============================================================
KEEP_OPEN = [
    (0.80, 13.90),   # Greeting + 2,081평 intro
    (14.55, 24.10),  # 2억 8천, 평당 14만원 미만
    (24.40, 36.75),  # 농업인 저렴한 농지 문의 증가
    (43.35, 58.65),  # 농업인·임업인·태양광 추천 + 인근 태양광 선로
    (70.65, 73.60),  # 화면 돌려서 빠르게 안내해 드릴게요
]

KEEP_FIELD = [
    (77.45, 86.10),   # 서귀포시 대정읍 동일리, 건축은 패스
    (86.10, 105.05),  # 농사·임업 추천 + 올리브·블루베리
    (105.15, 119.85), # 주변 태양광 선로 확인 + 총 2,081평 여러 필지
    (124.05, 143.75), # 폭 4m 시멘트 도로 + 차량 이동 편함 + 80~90m 지방도
    (144.00, 162.75), # 땅 모양 지도 참고 + 도로 양호 + 지목 전·임야
    (170.10, 190.20), # 드론 영상·땅 모양 참고 + 현장 주변 환경 체크
    (190.80, 208.15), # 2,081평 지도 확인 + 임야 구간 + 소나무 적음
    (209.95, 217.10), # 나무 심고 임업 관련 무리 없음
    (228.45, 245.10), # 시청 감사 + 더보기/댓글 안내 + 마무리 인사
]

EARTH_DUR = 7.0
BRIDGE_DUR = 2.5
OUTRO_DUR = 28.0


def build_time_mapper():
    """Map any original source timestamp -> new jump-cut timeline timestamp."""
    segments = []
    t_out = 0.0
    for s0, s1 in KEEP_OPEN:
        segments.append(("open", s0, s1, t_out, t_out + (s1 - s0)))
        t_out += (s1 - s0)
    earth_t0 = t_out
    earth_t1 = t_out + EARTH_DUR
    t_out = earth_t1
    for s0, s1 in KEEP_FIELD:
        segments.append(("field", s0, s1, t_out, t_out + (s1 - s0)))
        t_out += (s1 - s0)
    speech_end = t_out
    return segments, earth_t0, earth_t1, speech_end


def map_interval(segments, s0, s1):
    """Project an original [s0, s1] range onto the new jump-cut timeline (returns list of [t0, t1])."""
    out = []
    for _, ks0, ks1, kt0, kt1 in segments:
        ov0 = max(s0, ks0)
        ov1 = min(s1, ks1)
        if ov1 - ov0 > 0.25:
            out.append((kt0 + (ov0 - ks0), kt0 + (ov1 - ks0)))
    return out


# ============================================================
# 2) 10-YEAR YOUNGER ULTRA-NATURAL BROADCAST FACE RETOUCHER
# ============================================================
def find_face_box_by_skin(bgr: np.ndarray, prev_box=None):
    h, w = bgr.shape[:2]
    sx0, sy0, sx1, sy1 = int(w * 0.20), int(h * 0.02), int(w * 0.80), int(h * 0.65)
    sub = bgr[sy0:sy1, sx0:sx1]
    ycrcb = cv2.cvtColor(sub, cv2.COLOR_BGR2YCrCb)
    skin = cv2.inRange(ycrcb, np.array([45, 132, 82]), np.array([250, 178, 130]))
    skin = cv2.morphologyEx(skin, cv2.MORPH_OPEN, np.ones((7, 7), np.uint8))
    skin = cv2.morphologyEx(skin, cv2.MORPH_CLOSE, np.ones((19, 19), np.uint8))
    num, _, stats, _ = cv2.connectedComponentsWithStats(skin)
    if num <= 1:
        return prev_box
    best = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    if stats[best, cv2.CC_STAT_AREA] < 8000:
        return prev_box
    cur = np.array([
        sx0 + stats[best, cv2.CC_STAT_LEFT],
        sy0 + stats[best, cv2.CC_STAT_TOP],
        stats[best, cv2.CC_STAT_WIDTH],
        stats[best, cv2.CC_STAT_HEIGHT],
    ], dtype=np.float32)
    if prev_box is not None:
        # Smooth temporal EMA so ROI never jitters!
        cur = prev_box * 0.72 + cur * 0.28
    return cur


def retouch_frame_10yr(bgr: np.ndarray, box) -> np.ndarray:
    if box is None:
        return bgr
    h, w = bgr.shape[:2]
    fx, fy, fw, fh = [int(v) for v in box]
    x0 = max(0, fx - int(fw * 0.18))
    y0 = max(0, fy - int(fh * 0.18))
    x1 = min(w, fx + fw + int(fw * 0.18))
    y1 = min(h, fy + fh + int(fh * 0.22))
    if x1 - x0 < 60 or y1 - y0 < 60:
        return bgr

    roi = bgr[y0:y1, x0:x1]
    rh, rw = roi.shape[:2]

    ycrcb = cv2.cvtColor(roi, cv2.COLOR_BGR2YCrCb)
    skin = cv2.inRange(ycrcb, np.array([45, 130, 82]), np.array([250, 178, 132]))

    ell = np.zeros((rh, rw), dtype=np.float32)
    cv2.ellipse(ell, (rw // 2, int(rh * 0.48)), (int(rw * 0.44), int(rh * 0.46)), 0, 0, 360, 1.0, -1)
    ell = cv2.GaussianBlur(ell, (41, 41), 0)

    roi_gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
    gx = cv2.Sobel(roi_gray, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(roi_gray, cv2.CV_32F, 0, 1, ksize=3)
    edge_protect = np.clip(1.0 - (np.sqrt(gx * gx + gy * gy) / 195.0), 0.0, 1.0)
    edge_protect = cv2.GaussianBlur(edge_protect, (7, 7), 0)

    eye_band = np.ones((rh, rw), dtype=np.float32)
    eye_band[int(rh * 0.30):int(rh * 0.42), int(rw * 0.18):int(rw * 0.82)] = 0.12
    eye_band = cv2.GaussianBlur(eye_band, (21, 21), 0)

    skin_f = cv2.GaussianBlur(skin.astype(np.float32) / 255.0, (19, 19), 0)
    mask_3 = np.clip(skin_f * ell * edge_protect * eye_band, 0.0, 1.0)[:, :, None]

    # Fast 10-year rejuvenation: bilateral + wrinkle-valley lift + natural pore micro-texture restore
    sm = cv2.bilateralFilter(roi, d=15, sigmaColor=82, sigmaSpace=50)
    sm = cv2.bilateralFilter(sm, d=11, sigmaColor=65, sigmaSpace=38)
    wide_blur = cv2.GaussianBlur(roi.astype(np.float32), (31, 31), 0)
    rejuv_base = sm.astype(np.float32) * 0.55 + np.maximum(sm.astype(np.float32), wide_blur * 0.97) * 0.45

    low_base = cv2.GaussianBlur(roi.astype(np.float32), (9, 9), 0)
    high_tex = np.clip(roi.astype(np.float32) - low_base, -18, 18)
    rejuv = np.clip(rejuv_base + high_tex * 0.22, 0, 255).astype(np.uint8)

    rejuv_lab = cv2.cvtColor(rejuv, cv2.COLOR_BGR2LAB).astype(np.float32)
    L = rejuv_lab[:, :, 0]
    rejuv_lab[:, :, 0] = np.clip(L + (1.0 - L / 255.0) * 19.0, 0, 255)
    rejuv_lab[:, :, 1] = np.clip(rejuv_lab[:, :, 1] + 2.0, 0, 255)
    rejuv_lab[:, :, 2] = np.clip(rejuv_lab[:, :, 2] + 1.2, 0, 255)
    rejuv_bgr = cv2.cvtColor(rejuv_lab.astype(np.uint8), cv2.COLOR_LAB2BGR).astype(np.float32)

    blended = roi.astype(np.float32) * (1.0 - mask_3 * 0.94) + rejuv_bgr * (mask_3 * 0.94)
    blur_eye = cv2.GaussianBlur(blended, (5, 5), 0)
    eye_sharp = np.clip(blended + (blended - blur_eye) * 0.45, 0, 255)
    inv_eye = (1.0 - eye_band)[:, :, None] * ell[:, :, None]
    final_roi = np.clip(blended * (1.0 - inv_eye * 0.6) + eye_sharp * (inv_eye * 0.6), 0, 255).astype(np.uint8)

    out = bgr.copy()
    out[y0:y1, x0:x1] = final_roi
    return out


def render_retouched_opening() -> Path:
    """Pre-render the jump-cut opening (~53s) with 10-year younger face retouching via FFmpeg pipe."""
    out_open = ASSETS / "opening_retouched_10yr.mp4"
    # First concat the KEEP_OPEN raw video slices into one clean 30fps 1080p stream
    raw_open = ASSETS / "opening_jumpcut_raw.mp4"
    inputs = []
    fc = []
    vlabs = []
    for i, (s0, s1) in enumerate(KEEP_OPEN):
        inputs += ["-ss", f"{s0:.3f}", "-t", f"{s1 - s0:.3f}", "-i", MAIN_CLIP]
        fc.append(f"[{i}:v]fps=30,scale=1920:1080,setsar=1,setpts=PTS-STARTPTS[v{i}]")
        vlabs.append(f"[v{i}]")
    fc.append(f"{''.join(vlabs)}concat=n={len(KEEP_OPEN)}:v=1:a=0[vo]")
    subprocess.run([
        FFMPEG, "-y", *inputs, "-filter_complex", ";".join(fc), "-map", "[vo]",
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "16", "-pix_fmt", "yuv420p", str(raw_open)
    ], check=True, stderr=subprocess.DEVNULL)

    # Stream frames from FFmpeg -> retouch_frame_10yr -> FFmpeg H.264 (Unicode-safe, zero temp PNGs!)
    W, H = 1920, 1080
    dec = subprocess.Popen([
        FFMPEG, "-i", str(raw_open), "-f", "rawvideo", "-pix_fmt", "bgr24", "-"
    ], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    enc = subprocess.Popen([
        FFMPEG, "-y", "-f", "rawvideo", "-vcodec", "rawvideo", "-pix_fmt", "bgr24",
        "-s", f"{W}x{H}", "-r", "30", "-i", "-",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", str(out_open)
    ], stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)

    frame_bytes = W * H * 3
    prev_box = None
    f_idx = 0
    while True:
        buf = dec.stdout.read(frame_bytes)
        if len(buf) < frame_bytes:
            break
        frame = np.frombuffer(buf, dtype=np.uint8).reshape((H, W, 3))
        # Update skin box every 3 frames for speed & rock-solid stability
        if f_idx % 3 == 0 or prev_box is None:
            prev_box = find_face_box_by_skin(frame, prev_box)
        out_f = retouch_frame_10yr(frame, prev_box)
        enc.stdin.write(out_f.tobytes())
        f_idx += 1
        if f_idx % 300 == 0:
            print(f"  Retouched {f_idx} opening frames...")

    dec.stdout.close(); dec.wait()
    enc.stdin.close(); enc.wait()
    print(f"RETOUCHED OPENING DONE: {f_idx} frames -> {out_open}")
    return out_open


def fmt_srt_time(sec: float) -> str:
    ms = int(round(sec * 1000))
    return f"{ms//3600000:02d}:{(ms%3600000)//60000:02d}:{(ms%60000)//1000:02d},{ms%1000:03d}"


def fmt_ass_time(sec: float) -> str:
    cs = int(round(sec * 100))
    return f"{cs//360000:d}:{(cs%360000)//6000:02d}:{(cs%6000)//100:02d}.{cs%100:02d}"


def export_resynced_subtitles(segments):
    srt_lines, ass_events = [], []
    idx = 1
    for sub in PLAN["subtitles"]:
        mapped = map_interval(segments, sub["start"], sub["end"])
        for t0, t1 in mapped:
            srt_lines.append(f"{idx}\n{fmt_srt_time(t0)} --> {fmt_srt_time(t1)}\n{sub['text']}\n")
            txt = sub["text"].replace("\n", "\\N")
            ass_events.append(f"Dialogue: 0,{fmt_ass_time(t0)},{fmt_ass_time(t1)},MainSub,,0,0,0,,{txt}")
            idx += 1

    srt_p = OUT / "0791_subtitles.srt"
    srt_p.write_text("\n".join(srt_lines), encoding="utf-8")

    ass_content = """[Script Info]
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: MainSub,Malgun Gothic,42,&H00FFFFFF,&H000000FF,&H45000000,&H60000000,-1,0,0,0,100,100,0,0,3,14,0,2,80,80,44,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
""" + "\n".join(ass_events) + "\n"
    ass_p = ASSETS / "0791_subtitles_v2.ass"
    ass_p.write_text(ass_content, encoding="utf-8")
    return srt_p, ass_p


def build_final_master():
    segments, earth_t0, earth_t1, speech_end = build_time_mapper()
    total_dur = speech_end + BRIDGE_DUR + OUTRO_DUR
    print(f"Timeline: Opening(0..{earth_t0:.2f}s) + Earth({earth_t0:.2f}..{earth_t1:.2f}s) + Field({earth_t1:.2f}..{speech_end:.2f}s) + Outro = {total_dur:.2f}s")

    # 1) Retouch opening face frames (10yr younger!)
    retouched_open = render_retouched_opening()

    # 2) Export auto-resynced subtitles
    srt_p, ass_p = export_resynced_subtitles(segments)
    print(f"Resynced subtitles exported: {srt_p}")

    # 3) Build video spine with retouched opening + Google Earth 3D Fly-in + jump-cut field tour (with map & drone B-roll) + bridge + drone outro!
    # Field B-roll inserts in original source time:
    # - 144.0..153.5 -> privacy-safe map
    # - 173.5..185.0 -> drone aerial (55.0..66.5)
    # - 190.8..199.5 -> privacy-safe map
    field_broll = [
        ("map", 144.00, 153.50, 0.0),
        ("drone", 173.50, 185.00, 55.0),
        ("map", 190.80, 199.50, 0.0),
    ]

    v_segs = [("open_retouched", 0.0, earth_t0), ("earth", 0.0, EARTH_DUR)]
    for ks0, ks1 in KEEP_FIELD:
        cur = ks0
        for btype, bs0, bs1, dstart in field_broll:
            ov0, ov1 = max(cur, bs0), min(ks1, bs1)
            if ov1 > ov0 + 0.1:
                if ov0 > cur + 0.05:
                    v_segs.append(("main", cur, ov0))
                if btype == "drone":
                    v_segs.append(("drone", dstart + (ov0 - bs0), dstart + (ov1 - bs0)))
                else:
                    v_segs.append(("map", 0.0, ov1 - ov0))
                cur = ov1
        if ks1 > cur + 0.05:
            v_segs.append(("main", cur, ks1))

    v_segs.append(("bridge", 0.0, BRIDGE_DUR))
    v_segs.append(("drone", 2.0, 2.0 + OUTRO_DUR))

    inputs = []
    fc = []
    v_labs = []
    idx = 0
    for stype, s0, s1 in v_segs:
        dur = s1 - s0
        if stype == "open_retouched":
            inputs += ["-i", str(retouched_open)]
            fc.append(f"[{idx}:v]fps=30,scale=1920:1080,setsar=1,setpts=PTS-STARTPTS[vs{idx}]")
        elif stype == "earth":
            inputs += ["-i", str(EARTH_CUT)]
            fc.append(f"[{idx}:v]fps=30,scale=1920:1080,setsar=1,setpts=PTS-STARTPTS[vs{idx}]")
        elif stype == "main":
            inputs += ["-ss", f"{s0:.3f}", "-t", f"{dur:.3f}", "-i", MAIN_CLIP]
            fc.append(f"[{idx}:v]fps=30,scale=1920:1080,setsar=1,setpts=PTS-STARTPTS[vs{idx}]")
        elif stype == "drone":
            inputs += ["-ss", f"{s0:.3f}", "-t", f"{dur:.3f}", "-i", DRONE_CLIP]
            fc.append(f"[{idx}:v]fps=30,scale=1920:1080,setsar=1,setpts=PTS-STARTPTS[vs{idx}]")
        elif stype == "map":
            inputs += ["-loop", "1", "-t", f"{dur:.3f}", "-r", "30", "-i", str(MAP_PNG)]
            fc.append(f"[{idx}:v]scale=1920:1080,setsar=1,setpts=PTS-STARTPTS[vs{idx}]")
        elif stype == "bridge":
            inputs += ["-loop", "1", "-t", f"{dur:.3f}", "-r", "30", "-i", str(BRIDGE_PNG)]
            fc.append(f"[{idx}:v]scale=1920:1080,setsar=1,setpts=PTS-STARTPTS[vs{idx}]")
        v_labs.append(f"[vs{idx}]")
        idx += 1

    # 4) 3-LAYER AUDIO MIX:
    #    Layer 1: Adobe Podcast Studio Voice (jump-cut with 0.02s micro-fades)
    #    Layer 2: Original Location Ambience Restoration (MAIN_CLIP audio filtered highpass=180,lowpass=4500 @ -30dB = 0.032!)
    #    Layer 3: Google Earth Whoosh/Chime SFX + Warm Ducked BGM
    enh_idx = idx; inputs += ["-i", str(ENH_AUDIO)]; idx += 1
    amb_idx = idx; inputs += ["-i", MAIN_CLIP]; idx += 1
    sfx_idx = idx; inputs += ["-i", str(EARTH_CUT)]; idx += 1
    bgm_idx = idx; inputs += ["-i", str(BGM_PATH)]; idx += 1

    # Compact branding / section / emphasis overlays (already built in assets/)
    brand_idx = idx; inputs += ["-i", str(ASSETS / "fast_brand.png")]; idx += 1
    dir_idx = idx; inputs += ["-i", str(ASSETS / "fast_dir.png")]; idx += 1
    outro_idx = idx; inputs += ["-i", str(ASSETS / "fast_outro.png")]; idx += 1

    sec_ins = []
    for i, s in enumerate(PLAN["section_badges"]):
        if s["start"] >= 246.0:
            sec_ins.append((idx, speech_end + BRIDGE_DUR, total_dur))
            inputs += ["-i", str(ASSETS / f"fast_sec_{i}.png")]
            idx += 1
        else:
            mapped = map_interval(segments, s["start"], s["end"])
            if mapped:
                inputs += ["-i", str(ASSETS / f"fast_sec_{i}.png")]
                sec_ins.append((idx, mapped[0][0], mapped[-1][1]))
                idx += 1

    emp_ins = []
    for i, e in enumerate(PLAN["emphasis_popups"]):
        mapped = map_interval(segments, e["start"], e["end"])
        if mapped:
            inputs += ["-i", str(ASSETS / f"fast_emp_{i}.png")]
            emp_ins.append((idx, mapped[0][0], mapped[-1][1]))
            idx += 1

    # Video pipeline: Concat -> Broadcast Color Grading -> ASS Subtitles -> Overlays -> Fade out
    fc.append(f"{''.join(v_labs)}concat=n={len(v_labs)}:v=1:a=0[vraw]")
    cg_vf = (
        "curves=all='0/0 0.22/0.19 0.5/0.53 0.78/0.82 1/1',"
        "eq=contrast=1.06:brightness=0.015:saturation=1.20:gamma=1.02,"
        "colorbalance=rs=0.01:gs=0.01:bs=-0.01:rm=0.025:gm=0.015:bm=-0.02:rh=0.01:gh=0.015:bh=0.025,"
        "unsharp=5:5:0.35:3:3:0.0"
    )
    fc.append(f"[vraw]{cg_vf}[vgraded]")
    ass_esc = str(ass_p).replace("\\", "/").replace(":", "\\:")
    fc.append(f"[vgraded]ass='{ass_esc}'[vsub]")

    fc.append(f"[vsub][{brand_idx}:v]overlay=0:0[vb1]")
    fc.append(f"[vb1][{dir_idx}:v]overlay=36:700:enable='between(t,0.8,17.0)'[vb2]")
    fc.append(f"[vb2][{outro_idx}:v]overlay=170:875:enable='between(t,{speech_end + BRIDGE_DUR + 1.5:.2f},{total_dur:.2f})'[vb3]")

    prev = "vb3"
    for k, (in_i, t0, t1) in enumerate(sec_ins):
        nxt = f"vs_ov_{k}"
        fc.append(f"[{prev}][{in_i}:v]overlay=20:74:enable='between(t,{t0:.2f},{t1:.2f})'[{nxt}]")
        prev = nxt
    for k, (in_i, t0, t1) in enumerate(emp_ins):
        nxt = f"ve_ov_{k}"
        fc.append(f"[{prev}][{in_i}:v]overlay=160:745:enable='between(t,{t0:.2f},{t1:.2f})'[{nxt}]")
        prev = nxt
    fc.append(f"[{prev}]fade=t=out:st={total_dur - 1.2:.2f}:d=1.2[vfinal]")

    # Audio pipeline: Build phase-locked jump-cut Adobe voice + Original Ambience (-30dB) + Earth SFX + Ducked BGM
    v_a_labs = []
    amb_a_labs = []
    ai = 0
    for s0, s1 in KEEP_OPEN:
        dur = s1 - s0
        fc.append(f"[{enh_idx}:a]atrim={s0:.3f}:{s1:.3f},aresample=48000,aformat=channel_layouts=stereo,asetpts=PTS-STARTPTS,afade=t=in:st=0:d=0.02,afade=t=out:st={max(0,dur-0.02):.3f}:d=0.02[ev{ai}]")
        fc.append(f"[{amb_idx}:a]atrim={s0:.3f}:{s1:.3f},aresample=48000,aformat=channel_layouts=stereo,asetpts=PTS-STARTPTS,highpass=f=180,lowpass=f=4500,volume=0.032,afade=t=in:st=0:d=0.02,afade=t=out:st={max(0,dur-0.02):.3f}:d=0.02[am{ai}]")
        v_a_labs.append(f"[ev{ai}]"); amb_a_labs.append(f"[am{ai}]"); ai += 1

    # Earth SFX slot
    fc.append(f"[{sfx_idx}:a]aresample=48000,aformat=channel_layouts=stereo,asetpts=PTS-STARTPTS[ev_earth]")
    fc.append(f"anullsrc=r=48000:cl=stereo,atrim=0:{EARTH_DUR:.3f},asetpts=PTS-STARTPTS[am_earth]")
    v_a_labs.append("[ev_earth]"); amb_a_labs.append("[am_earth]")

    for s0, s1 in KEEP_FIELD:
        dur = s1 - s0
        fc.append(f"[{enh_idx}:a]atrim={s0:.3f}:{s1:.3f},aresample=48000,aformat=channel_layouts=stereo,asetpts=PTS-STARTPTS,afade=t=in:st=0:d=0.02,afade=t=out:st={max(0,dur-0.02):.3f}:d=0.02[ev{ai}]")
        fc.append(f"[{amb_idx}:a]atrim={s0:.3f}:{s1:.3f},aresample=48000,aformat=channel_layouts=stereo,asetpts=PTS-STARTPTS,highpass=f=180,lowpass=f=4500,volume=0.032,afade=t=in:st=0:d=0.02,afade=t=out:st={max(0,dur-0.02):.3f}:d=0.02[am{ai}]")
        v_a_labs.append(f"[ev{ai}]"); amb_a_labs.append(f"[am{ai}]"); ai += 1

    n_ac = len(v_a_labs)
    fc.append(f"{''.join(v_a_labs)}concat=n={n_ac}:v=0:a=1,loudnorm=I=-16:TP=-1.5:LRA=11,apad=whole_dur={total_dur:.2f}[a_voice_main]")
    fc.append(f"{''.join(amb_a_labs)}concat=n={n_ac}:v=0:a=1,apad=whole_dur={total_dur:.2f}[a_ambience]")
    fc.append(
        f"[{bgm_idx}:a]aresample=48000,atrim=0:{total_dur:.2f},asetpts=PTS-STARTPTS,"
        f"volume='if(between(t,{earth_t0:.2f},{earth_t1:.2f}),0.05,if(lt(t,{speech_end:.2f}),0.11,if(lt(t,{speech_end + BRIDGE_DUR:.2f}),0.22,0.45)))':eval=frame,"
        f"afade=t=in:st=0:d=1.5,afade=t=out:st={total_dur - 2.0:.2f}:d=2.0[a_bgm]"
    )
    fc.append("[a_voice_main][a_ambience][a_bgm]amix=inputs=3:duration=first:dropout_transition=2:normalize=0[afinal]")

    out_master = OUT / "0791_longform_final.mp4"
    cmd = [
        FFMPEG, "-y", *inputs,
        "-filter_complex", ";\n".join(fc),
        "-map", "[vfinal]", "-map", "[afinal]",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
        str(out_master),
    ]
    print(f"Rendering FINAL MASTER ({total_dur:.1f}s)...")
    res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if res.returncode != 0:
        print("MASTER ERR:\n", res.stderr[-2000:])
        raise SystemExit(res.returncode)
    print(f"FINAL MASTER DONE: {out_master} ({out_master.stat().st_size / (1024*1024):.2f} MB)")


if __name__ == "__main__":
    build_final_master()
