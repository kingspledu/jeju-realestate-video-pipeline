import json
import math
import subprocess
import wave
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import imageio_ffmpeg

BASE = Path(r".")
PLAN_PATH = BASE / "edit_plan.json"
ASSETS = BASE / "assets"
OUT = BASE / "output"
ASSETS.mkdir(parents=True, exist_ok=True)
OUT.mkdir(parents=True, exist_ok=True)

FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
FONT_BOLD = r"C:\Windows\Fonts\malgunbd.ttf"
FONT_REG = r"C:\Windows\Fonts\malgun.ttf"

PLAN = json.loads(PLAN_PATH.read_text(encoding="utf-8"))
MAIN_CLIP = PLAN["sources"]["main_clip"]
DRONE_CLIP = PLAN["sources"]["drone_clip"]
EARTH_CUT = OUT / "0791_earth_flyin.mp4"
MAP_PNG = ASSETS / "map_card_1920x1080.png"
BGM_PATH = ASSETS / "bgm_warm.wav"

# Exact insertion point of the 7.0s Google Earth 3D Fly-in cut (right after "화면 돌려서 빠르게 안내를 해 드리도록 할게요")
EARTH_INSERT_AT = 77.9
EARTH_DUR = 7.0


def shift_t(t: float) -> float:
    return t + EARTH_DUR if t >= EARTH_INSERT_AT - 0.05 else t


def fmt_srt_time(sec: float) -> str:
    ms = int(round(sec * 1000))
    h = ms // 3600000
    m = (ms % 3600000) // 60000
    s = (ms % 60000) // 1000
    rem = ms % 1000
    return f"{h:02d}:{m:02d}:{s:02d},{rem:03d}"


def fmt_ass_time(sec: float) -> str:
    cs = int(round(sec * 100))
    h = cs // 360000
    m = (cs % 360000) // 6000
    s = (cs % 6000) // 100
    rem = cs % 100
    return f"{h:d}:{m:02d}:{s:02d}.{rem:02d}"


def export_subtitles():
    srt_lines = []
    ass_events = []
    for idx, sub in enumerate(PLAN["subtitles"], 1):
        t0 = shift_t(sub["start"])
        t1 = shift_t(sub["end"])
        srt_lines.append(f"{idx}\n{fmt_srt_time(t0)} --> {fmt_srt_time(t1)}\n{sub['text']}\n")
        txt = sub["text"].replace("\n", "\\N")
        ass_events.append(f"Dialogue: 0,{fmt_ass_time(t0)},{fmt_ass_time(t1)},MainSub,,0,0,0,,{txt}")

    srt_path = OUT / "0791_subtitles.srt"
    srt_path.write_text("\n".join(srt_lines), encoding="utf-8")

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

    ass_path = ASSETS / "0791_subtitles_shifted.ass"
    ass_path.write_text(ass_content, encoding="utf-8")
    return srt_path, ass_path


def make_compact_assets():
    """Generate compact bounding-box PNG overlays so FFmpeg compositing is 10x faster!"""
    # 1) Top bar branding (1920x80)
    b = Image.new("RGBA", (1920, 80), (0, 0, 0, 0))
    d = ImageDraw.Draw(b)
    f_num = ImageFont.truetype(FONT_BOLD, 30)
    txt_num = f"매물번호 {PLAN['listing_id']}"
    nw = d.textbbox((0, 0), txt_num, font=f_num)[2] + 40
    d.rounded_rectangle([20, 16, 20 + nw, 64], radius=10, fill=(255, 255, 255, 238))
    d.text((40, 22), txt_num, font=f_num, fill=(20, 24, 34, 255))

    f_wm = ImageFont.truetype(FONT_BOLD, 28)
    txt_wm = PLAN["channel_name"]
    ww = d.textbbox((0, 0), txt_wm, font=f_wm)[2] + 44
    wx0 = 1920 - ww - 20
    d.rounded_rectangle([wx0, 16, 1900, 64], radius=10, fill=(37, 99, 235, 215), outline=(255, 255, 255, 180), width=2)
    d.text((wx0 + 22, 22), txt_wm, font=f_wm, fill=(255, 255, 255, 255))
    brand_p = ASSETS / "fast_brand.png"
    b.save(brand_p)

    # 2) Opening director card (420x175 at x=36, y=700)
    dc = Image.new("RGBA", (420, 175), (0, 0, 0, 0))
    dd = ImageDraw.Draw(dc)
    dd.rounded_rectangle([2, 2, 416, 171], radius=16, fill=(20, 32, 24, 218), outline=(218, 178, 86, 235), width=3)
    dd.text((26, 20), PLAN["agent_name"], font=ImageFont.truetype(FONT_BOLD, 38), fill=(255, 232, 130, 255))
    dd.text((26, 74), PLAN["agent_title"], font=ImageFont.truetype(FONT_REG, 22), fill=(230, 238, 232, 255))
    dd.text((26, 112), PLAN["agent_phone"], font=ImageFont.truetype(FONT_BOLD, 30), fill=(255, 255, 255, 255))
    dir_p = ASSETS / "fast_dir.png"
    dc.save(dir_p)

    # 3) Outro bar (1580x155 at x=170, y=875)
    ob = Image.new("RGBA", (1580, 155), (0, 0, 0, 0))
    od = ImageDraw.Draw(ob)
    od.rounded_rectangle([4, 4, 1576, 151], radius=20, fill=(12, 18, 30, 222), outline=(255, 204, 0, 225), width=3)
    f1 = ImageFont.truetype(FONT_BOLD, 39)
    f2 = ImageFont.truetype(FONT_REG, 29)
    t1 = f"매매가 {PLAN['price_display']}  |  총 2,081평 (평당 14만원 미만)  |  서귀포시 대정읍 동일리"
    t2 = f"매물 문의: {PLAN['channel_name']} {PLAN['agent_name']}  {PLAN['agent_phone']}   (상세 지번은 문의 시 안내)"
    w1 = od.textbbox((0, 0), t1, font=f1)[2]
    w2 = od.textbbox((0, 0), t2, font=f2)[2]
    od.text(((1580 - w1) // 2, 24), t1, font=f1, fill=(255, 224, 66, 255))
    od.text(((1580 - w2) // 2, 86), t2, font=f2, fill=(240, 245, 255, 255))
    outro_p = ASSETS / "fast_outro.png"
    ob.save(outro_p)

    # 4) Bridge card (1920x1080)
    br = Image.new("RGBA", (1920, 1080), (10, 15, 26, 240))
    bd = ImageDraw.Draw(br)
    fb1 = ImageFont.truetype(FONT_BOLD, 74)
    fb2 = ImageFont.truetype(FONT_BOLD, 38)
    bt1 = "드론 항공 영상이 이어집니다"
    bt2 = f"{PLAN['channel_name']}  |  매물번호 {PLAN['listing_id']}  |  매매가 {PLAN['price_display']}"
    bw1 = bd.textbbox((0, 0), bt1, font=fb1)[2]
    bw2 = bd.textbbox((0, 0), bt2, font=fb2)[2]
    bd.text(((1920 - bw1) // 2, 440), bt1, font=fb1, fill=(255, 255, 255, 255))
    bd.rounded_rectangle([540, 560, 1380, 566], radius=3, fill=(255, 204, 0, 255))
    bd.text(((1920 - bw2) // 2, 600), bt2, font=fb2, fill=(255, 224, 66, 255))
    bridge_p = ASSETS / "fast_bridge.png"
    br.save(bridge_p)

    # 5) Compact section badges (420x56 at x=20, y=74)
    sec_list = []
    f_sec = ImageFont.truetype(FONT_BOLD, 28)
    for i, s in enumerate(PLAN["section_badges"]):
        si = Image.new("RGBA", (420, 56), (0, 0, 0, 0))
        sd = ImageDraw.Draw(si)
        sw = sd.textbbox((0, 0), s["text"], font=f_sec)[2] + 40
        sd.rounded_rectangle([0, 0, min(418, sw), 48], radius=10, fill=(15, 23, 42, 225), outline=(255, 255, 255, 95), width=2)
        sd.text((20, 7), s["text"], font=f_sec, fill=(255, 255, 255, 255))
        sp = ASSETS / f"fast_sec_{i}.png"
        si.save(sp)
        sec_list.append((sp, shift_t(s["start"]), shift_t(s["end"])))

    # 6) Compact emphasis popups (1600x180 at x=160, y=745)
    emp_list = []
    fe1 = ImageFont.truetype(FONT_BOLD, 56)
    fe2 = ImageFont.truetype(FONT_BOLD, 46)
    for i, e in enumerate(PLAN["emphasis_popups"]):
        ei = Image.new("RGBA", (1600, 180), (0, 0, 0, 0))
        ed = ImageDraw.Draw(ei)
        l1, l2 = e["line1"], e["line2"]
        b1 = ed.textbbox((0, 0), l1, font=fe1, stroke_width=7)
        w1, h1 = b1[2] - b1[0], b1[3] - b1[1]
        csz = 52
        tot = w1 + 18 + csz
        x1 = (1600 - tot) // 2
        y1 = 12 if l2 else 54
        ed.text((x1, y1), l1, font=fe1, fill=(255, 255, 255, 255), stroke_width=7, stroke_fill=(0, 0, 0, 240))
        # Crisp vector green checkmark
        cx, cy, r = x1 + w1 + 18 + csz // 2, y1 + h1 // 2 + 6, csz // 2
        ed.rounded_rectangle([cx - r, cy - r, cx + r, cy + r], radius=10, fill=(34, 197, 94, 255), outline=(255, 255, 255, 255), width=3)
        ed.line([(cx - r * 0.48, cy + r * 0.02), (cx - r * 0.12, cy + r * 0.38), (cx + r * 0.48, cy - r * 0.36)], fill=(255, 255, 255, 255), width=7, joint="curve")
        if l2:
            w2 = ed.textbbox((0, 0), l2, font=fe2, stroke_width=6)[2]
            ed.text(((1600 - w2) // 2, y1 + 78), l2, font=fe2, fill=(255, 224, 66, 255), stroke_width=6, stroke_fill=(0, 0, 0, 240))
        ep = ASSETS / f"fast_emp_{i}.png"
        ei.save(ep)
        emp_list.append((ep, shift_t(e["start"]), shift_t(e["end"])))

    return brand_p, dir_p, outro_p, bridge_p, sec_list, emp_list


def build_longform_fast(ass_path: Path):
    brand_p, dir_p, outro_p, bridge_p, sec_list, emp_list = make_compact_assets()
    main_dur = 246.7
    bridge_dur = 2.5
    outro_dur = 32.0
    total_dur = main_dur + EARTH_DUR + bridge_dur + outro_dur

    # Build timeline video & voice segments with the 7.0s Google Earth 3D Fly-in right at t=77.9s!
    inserts = sorted(PLAN["broll_inserts"], key=lambda x: x["timeline_start"])
    v_segs = []
    # Part 1: Opening (0 .. 77.9s) with any inserts before 77.9s
    cur = 0.0
    for ins in [x for x in inserts if x["timeline_start"] < EARTH_INSERT_AT]:
        if ins["timeline_start"] > cur:
            v_segs.append(("main", cur, ins["timeline_start"]))
        v_segs.append(("drone", ins["drone_start"], ins["drone_start"] + (ins["timeline_end"] - ins["timeline_start"])))
        cur = ins["timeline_end"]
    if cur < EARTH_INSERT_AT:
        v_segs.append(("main", cur, EARTH_INSERT_AT))

    # INSERT: 7.0s Google Earth 3D Fly-in!
    v_segs.append(("earth", 0.0, EARTH_DUR))

    # Part 2: Field tour (77.9 .. 246.7s) with map & drone B-roll inserts
    cur = EARTH_INSERT_AT
    for ins in [x for x in inserts if x["timeline_start"] >= EARTH_INSERT_AT]:
        if ins["timeline_start"] > cur:
            v_segs.append(("main", cur, ins["timeline_start"]))
        if ins["type"] == "drone":
            v_segs.append(("drone", ins["drone_start"], ins["drone_start"] + (ins["timeline_end"] - ins["timeline_start"])))
        else:
            v_segs.append(("map", 0.0, ins["timeline_end"] - ins["timeline_start"]))
        cur = ins["timeline_end"]
    if cur < main_dur:
        v_segs.append(("main", cur, main_dur))

    # Bridge + 32s Drone Outro
    v_segs.append(("bridge", 0.0, bridge_dur))
    v_segs.append(("drone", 2.0, 2.0 + outro_dur))

    inputs = []
    fc = []
    v_labels = []
    idx = 0
    for stype, s0, s1 in v_segs:
        dur = s1 - s0
        if stype == "main":
            inputs += ["-ss", f"{s0:.3f}", "-t", f"{dur:.3f}", "-i", MAIN_CLIP]
            fc.append(f"[{idx}:v]fps=30,scale=1920:1080,setsar=1,setpts=PTS-STARTPTS[vs{idx}]")
        elif stype == "drone":
            inputs += ["-ss", f"{s0:.3f}", "-t", f"{dur:.3f}", "-i", DRONE_CLIP]
            fc.append(f"[{idx}:v]fps=30,scale=1920:1080,setsar=1,setpts=PTS-STARTPTS[vs{idx}]")
        elif stype == "earth":
            inputs += ["-i", str(EARTH_CUT)]
            fc.append(f"[{idx}:v]fps=30,scale=1920:1080,setsar=1,setpts=PTS-STARTPTS[vs{idx}]")
        elif stype == "map":
            inputs += ["-loop", "1", "-t", f"{dur:.3f}", "-r", "30", "-i", str(MAP_PNG)]
            fc.append(f"[{idx}:v]scale=1920:1080,setsar=1,setpts=PTS-STARTPTS[vs{idx}]")
        elif stype == "bridge":
            inputs += ["-loop", "1", "-t", f"{dur:.3f}", "-r", "30", "-i", str(bridge_p)]
            fc.append(f"[{idx}:v]scale=1920:1080,setsar=1,setpts=PTS-STARTPTS[vs{idx}]")
        v_labels.append(f"[vs{idx}]")
        idx += 1

    # Audio spine: main(0..77.9) + earth_sfx(7.0s) + main(77.9..246.7) + silence(34.5s), mixed with warm BGM!
    a1_idx = idx; inputs += ["-ss", "0", "-t", f"{EARTH_INSERT_AT:.3f}", "-i", MAIN_CLIP]; idx += 1
    ae_idx = idx; inputs += ["-i", str(EARTH_CUT)]; idx += 1
    a2_idx = idx; inputs += ["-ss", f"{EARTH_INSERT_AT:.3f}", "-t", f"{main_dur - EARTH_INSERT_AT:.3f}", "-i", MAIN_CLIP]; idx += 1
    bgm_idx = idx; inputs += ["-i", str(BGM_PATH)]; idx += 1

    brand_idx = idx; inputs += ["-i", str(brand_p)]; idx += 1
    dir_idx = idx; inputs += ["-i", str(dir_p)]; idx += 1
    outro_idx = idx; inputs += ["-i", str(outro_p)]; idx += 1

    sec_ins = []
    for sp, t0, t1 in sec_list:
        inputs += ["-i", str(sp)]
        sec_ins.append((idx, t0, t1))
        idx += 1

    emp_ins = []
    for ep, t0, t1 in emp_list:
        inputs += ["-i", str(ep)]
        emp_ins.append((idx, t0, t1))
        idx += 1

    fc.append(f"{''.join(v_labels)}concat=n={len(v_labels)}:v=1:a=0[vbase]")
    ass_esc = str(ass_path).replace("\\", "/").replace(":", "\\:")
    fc.append(f"[vbase]ass='{ass_esc}'[vsub]")

    fc.append(f"[vsub][{brand_idx}:v]overlay=0:0[vb1]")
    fc.append(f"[vb1][{dir_idx}:v]overlay=36:700:enable='between(t,1.0,18.0)'[vb2]")
    fc.append(f"[vb2][{outro_idx}:v]overlay=170:875:enable='between(t,{main_dur + EARTH_DUR + bridge_dur + 2.0:.2f},{total_dur:.2f})'[vb3]")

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

    # Audio mixing
    fc.append(f"[{a1_idx}:a]aresample=48000,aformat=channel_layouts=stereo,asetpts=PTS-STARTPTS[ap1]")
    fc.append(f"[{ae_idx}:a]aresample=48000,aformat=channel_layouts=stereo,asetpts=PTS-STARTPTS[ape]")
    fc.append(f"[{a2_idx}:a]aresample=48000,aformat=channel_layouts=stereo,asetpts=PTS-STARTPTS[ap2]")
    fc.append(f"[ap1][ape][ap2]concat=n=3:v=0:a=1,loudnorm=I=-16:TP=-1.5:LRA=11,apad=whole_dur={total_dur:.2f}[avoice]")

    speech_end = main_dur + EARTH_DUR
    fc.append(
        f"[{bgm_idx}:a]aresample=48000,atrim=0:{total_dur:.2f},asetpts=PTS-STARTPTS,"
        f"volume='if(between(t,{EARTH_INSERT_AT:.2f},{EARTH_INSERT_AT + EARTH_DUR:.2f}),0.05,if(lt(t,{speech_end:.2f}),0.11,if(lt(t,{speech_end + bridge_dur:.2f}),0.22,0.45)))':eval=frame,"
        f"afade=t=in:st=0:d=1.5,afade=t=out:st={total_dur - 2.0:.2f}:d=2.0[abgm]"
    )
    fc.append("[avoice][abgm]amix=inputs=2:duration=first:dropout_transition=2:normalize=0[afinal]")

    out_mp4 = OUT / "0791_longform.mp4"
    cmd = [
        FFMPEG, "-y", *inputs,
        "-filter_complex", ";\n".join(fc),
        "-map", "[vfinal]", "-map", "[afinal]",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
        str(out_mp4),
    ]
    print(f"Rendering FAST LONGFORM ({total_dur:.1f}s) with Google Earth 3D Fly-in...")
    res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if res.returncode != 0:
        print("LONGFORM ERR:\n", res.stderr[-2000:])
        raise SystemExit(res.returncode)
    print(f"LONGFORM DONE: {out_mp4} ({out_mp4.stat().st_size / (1024*1024):.2f} MB)")
    return out_mp4


def build_shorts_fast():
    W, H = 1080, 1920
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    for y in range(0, 520):
        draw.line([(0, y), (W, y)], fill=(10, 14, 24, int(205 * (1 - (y / 520) ** 1.8))))
    for y in range(1130, H):
        draw.line([(0, y), (W, y)], fill=(10, 14, 24, int(215 * ((y - 1130) / (H - 1130)) ** 0.7)))

    def ctext(text, y, font, fill, sw=0):
        w = draw.textbbox((0, 0), text, font=font, stroke_width=sw)[2]
        draw.text(((W - w) // 2, y), text, font=font, fill=fill, stroke_width=sw, stroke_fill=(0, 0, 0, 225))

    f_badge = ImageFont.truetype(FONT_BOLD, 34)
    btxt = f"{PLAN['channel_name']}  |  매물번호 {PLAN['listing_id']}"
    bw = draw.textbbox((0, 0), btxt, font=f_badge)[2] + 64
    draw.rounded_rectangle([(W - bw) // 2, 135, (W + bw) // 2, 197], radius=31, fill=(255, 204, 0, 245))
    draw.text(((W - bw) // 2 + 32, 145), btxt, font=f_badge, fill=(18, 20, 26, 255))

    f_title = ImageFont.truetype(FONT_BOLD, 72)
    ctext("평당 14만원 미만?!", 225, f_title, (255, 255, 255, 255), sw=4)
    ctext("제주 2,081평 초저가 토지", 316, f_title, (255, 224, 66, 255), sw=4)

    f_sub = ImageFont.truetype(FONT_BOLD, 36)
    stxt = f"매매가 {PLAN['price_display']}  ·  서귀포 대정읍 동일리"
    sw = draw.textbbox((0, 0), stxt, font=f_sub)[2] + 56
    draw.rounded_rectangle([(W - sw) // 2, 425, (W + sw) // 2, 487], radius=16, fill=(220, 38, 38, 235))
    draw.text(((W - sw) // 2 + 28, 435), stxt, font=f_sub, fill=(255, 255, 255, 255))

    draw.rectangle([0, 516, W, 520], fill=(255, 204, 0, 210))
    draw.rectangle([0, 1128, W, 1132], fill=(255, 204, 0, 210))

    draw.rounded_rectangle([60, 1475, W - 60, 1665], radius=24, fill=(18, 24, 38, 220), outline=(255, 255, 255, 65), width=2)
    ctext("총 2,081평 (전+임야)  |  4m 포장도로  |  지방도 80~90m", 1509, ImageFont.truetype(FONT_BOLD, 33), (240, 246, 255, 255))
    ctext(f"문의: {PLAN['channel_name']} {PLAN['agent_name']}  {PLAN['agent_phone']}", 1579, ImageFont.truetype(FONT_REG, 30), (255, 218, 90, 255))

    s_static = ASSETS / "shorts_static.png"
    img.save(s_static)

    cap_pngs = []
    for i, c in enumerate(PLAN["shorts_clips"]):
        ci = Image.new("RGBA", (W, 270), (0, 0, 0, 0))
        cd = ImageDraw.Draw(ci)
        f_tag = ImageFont.truetype(FONT_BOLD, 32)
        tw = cd.textbbox((0, 0), c["tag"], font=f_tag)[2] + 48
        cd.rounded_rectangle([(W - tw) // 2, 10, (W + tw) // 2, 64], radius=27, fill=(37, 99, 235, 235))
        cd.text(((W - tw) // 2 + 24, 16), c["tag"], font=f_tag, fill=(255, 255, 255, 255))
        f_l1, f_l2 = ImageFont.truetype(FONT_BOLD, 52), ImageFont.truetype(FONT_BOLD, 44)
        w1 = cd.textbbox((0, 0), c["line1"], font=f_l1, stroke_width=3)[2]
        w2 = cd.textbbox((0, 0), c["line2"], font=f_l2, stroke_width=3)[2]
        cd.text(((W - w1) // 2, 88), c["line1"], font=f_l1, fill=(255, 255, 255, 255), stroke_width=3, stroke_fill=(0, 0, 0, 230))
        cd.text(((W - w2) // 2, 164), c["line2"], font=f_l2, fill=(255, 224, 66, 255), stroke_width=3, stroke_fill=(0, 0, 0, 230))
        cp = ASSETS / f"shorts_cap_{i}.png"
        ci.save(cp)
        cap_pngs.append(cp)

    clips = PLAN["shorts_clips"]
    inputs = []
    for c in clips:
        dur = c["end"] - c["start"]
        inputs += ["-ss", f"{c['start']:.3f}", "-t", f"{dur:.3f}", "-i", MAIN_CLIP if c["source"] == "main" else DRONE_CLIP]

    bgm_i = len(clips); inputs += ["-i", str(BGM_PATH)]
    stat_i = bgm_i + 1; inputs += ["-i", str(s_static)]
    cap_start = stat_i + 1
    for cp in cap_pngs:
        inputs += ["-i", str(cp)]

    fc, v_labs, a_labs, windows = [], [], [], []
    t_cur = 0.0
    for i, c in enumerate(clips):
        dur = c["end"] - c["start"]
        fc.append(f"[{i}:v]fps=30,setsar=1,setpts=PTS-STARTPTS[sv{i}]")
        if c["source"] == "main":
            fc.append(f"[{i}:a]aresample=48000,aformat=channel_layouts=stereo,asetpts=PTS-STARTPTS,afade=t=in:st=0:d=0.08,afade=t=out:st={max(0, dur - 0.08):.3f}:d=0.08[sa{i}]")
        else:
            fc.append(f"anullsrc=r=48000:cl=stereo,atrim=0:{dur:.3f},asetpts=PTS-STARTPTS[sa{i}]")
        v_labs.append(f"[sv{i}]"); a_labs.append(f"[sa{i}]"); windows.append((i, t_cur, t_cur + dur)); t_cur += dur

    n = len(clips)
    fc.append(f"{''.join(v_labs)}concat=n={n}:v=1:a=0[svcat]")
    fc.append(f"{''.join(a_labs)}concat=n={n}:v=0:a=1[sacat]")
    fc.append("[svcat]split=2[sbg_in][sfg_in]")
    fc.append("[sbg_in]scale=270:480:force_original_aspect_ratio=increase,crop=270:480,boxblur=10:2,scale=1080:1920:flags=bilinear,eq=brightness=-0.22:saturation=0.8[sbg]")
    fc.append("[sfg_in]scale=1080:608:flags=lanczos[sfg]")
    fc.append("[sbg][sfg]overlay=0:520[sc0]")
    fc.append(f"[sc0][{stat_i}:v]overlay=0:0[sc1]")
    prev = "sc1"
    for i, t0, t1 in windows:
        nxt = "svfinal" if i == n - 1 else f"sc_cap_{i}"
        fc.append(f"[{prev}][{cap_start + i}:v]overlay=0:1185:enable='between(t,{t0:.3f},{t1:.3f})'[{nxt}]")
        prev = nxt
    fc.append("[sacat]loudnorm=I=-16:TP=-1.5:LRA=11[svoice]")
    fc.append(f"[{bgm_i}:a]aresample=48000,atrim=0:{t_cur:.3f},asetpts=PTS-STARTPTS,volume=0.14,afade=t=out:st={t_cur - 1.5:.2f}:d=1.5[sbgm]")
    fc.append("[svoice][sbgm]amix=inputs=2:duration=first:normalize=0[safinal]")

    out_shorts = OUT / "0791_shorts.mp4"
    cmd = [
        FFMPEG, "-y", *inputs, "-filter_complex", ";\n".join(fc),
        "-map", "[svfinal]", "-map", "[safinal]",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out_shorts),
    ]
    print(f"Rendering SHORTS ({t_cur:.1f}s)...")
    res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if res.returncode != 0:
        print("SHORTS ERR:\n", res.stderr[-2000:])
        raise SystemExit(res.returncode)
    print(f"SHORTS DONE: {out_shorts} ({out_shorts.stat().st_size / (1024*1024):.2f} MB)")


def build_thumbnail():
    raw_frame = ASSETS / "thumb_bg.jpg"
    subprocess.run([FFMPEG, "-y", "-ss", "00:01:02", "-i", DRONE_CLIP, "-frames:v", "1", "-vf", "scale=1280:720", "-update", "1", str(raw_frame)], capture_output=True, check=True)
    bg = Image.open(raw_frame).convert("RGBA")
    ov = Image.new("RGBA", (1280, 720), (0, 0, 0, 0))
    draw = ImageDraw.Draw(ov)
    for y in range(280, 720):
        draw.line([(0, y), (1280, y)], fill=(8, 12, 22, int(205 * ((y - 280) / 440) ** 1.1)))

    f_b = ImageFont.truetype(FONT_BOLD, 34)
    btxt = f"매물번호 {PLAN['listing_id']}  |  서귀포시 대정읍"
    bw = draw.textbbox((0, 0), btxt, font=f_b)[2] + 48
    draw.rounded_rectangle([34, 30, 34 + bw, 92], radius=14, fill=(255, 204, 0, 248))
    draw.text((58, 38), btxt, font=f_b, fill=(18, 20, 26, 255))

    f_ch = ImageFont.truetype(FONT_BOLD, 30)
    cw = draw.textbbox((0, 0), PLAN["channel_name"], font=f_ch)[2] + 44
    draw.rounded_rectangle([1246 - cw, 30, 1246, 86], radius=12, fill=(37, 99, 235, 230), outline=(255, 255, 255, 200), width=2)
    draw.text((1246 - cw + 22, 37), PLAN["channel_name"], font=f_ch, fill=(255, 255, 255, 255))

    draw.text((44, 360), "평당 14만원 미만?!", font=ImageFont.truetype(FONT_BOLD, 96), fill=(255, 224, 66, 255), stroke_width=8, stroke_fill=(0, 0, 0, 245))
    draw.text((44, 476), "제주 2,081평 초저가 토지", font=ImageFont.truetype(FONT_BOLD, 88), fill=(255, 255, 255, 255), stroke_width=8, stroke_fill=(0, 0, 0, 245))
    draw.text((48, 610), "농업인 · 임업인 · 태양광 부지 추천  |  4m 포장도로 · 지방도 인접", font=ImageFont.truetype(FONT_BOLD, 34), fill=(220, 235, 255, 255), stroke_width=3, stroke_fill=(0, 0, 0, 230))

    f_pr = ImageFont.truetype(FONT_BOLD, 56)
    pw = draw.textbbox((0, 0), PLAN["price_display"], font=f_pr)[2] + 56
    draw.rounded_rectangle([1242 - pw, 560, 1242, 658], radius=18, fill=(220, 38, 38, 245), outline=(255, 255, 255, 230), width=4)
    draw.text((1242 - pw + 28, 574), PLAN["price_display"], font=f_pr, fill=(255, 255, 255, 255))

    out_thumb = OUT / "0791_thumbnail.jpg"
    Image.alpha_composite(bg, ov).convert("RGB").save(out_thumb, quality=94)
    print(f"THUMBNAIL DONE: {out_thumb}")


def main():
    srt_p, ass_p = export_subtitles()
    print(f"Shifted subtitles exported: {srt_p}")
    build_longform_fast(ass_p)
    build_shorts_fast()
    build_thumbnail()
    print("ALL 0791 SUITE (WITH GOOGLE EARTH 3D FLY-IN) COMPLETED!")


if __name__ == "__main__":
    main()
