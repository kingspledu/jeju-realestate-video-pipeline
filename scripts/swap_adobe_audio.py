import json
import shutil
import subprocess
from pathlib import Path
import imageio_ffmpeg

BASE = Path(r".")
ASSETS = BASE / "assets"
OUT = BASE / "output"
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
PLAN = json.loads((BASE / "edit_plan.json").read_text(encoding="utf-8"))

# Copy Adobe Podcast enhanced audio into project assets
dl_mp3 = Path(r"./downloads\0791_voice_raw-enhanced-v2.mp3")
ENH_MP3 = ASSETS / "0791_voice_enhanced_adobe.mp3"
shutil.copy2(dl_mp3, ENH_MP3)
print(f"Copied enhanced audio: {ENH_MP3} ({ENH_MP3.stat().st_size / (1024*1024):.2f} MB)")

BGM_PATH = ASSETS / "bgm_warm.wav"
EARTH_CUT = OUT / "0791_earth_flyin.mp4"

# 1) Swap audio in 0791_longform.mp4 with -c:v copy (instant, lossless video!)
lf_in = OUT / "0791_longform.mp4"
lf_tmp = OUT / "0791_longform_enhanced_tmp.mp4"

main_dur = 246.7
earth_at = 77.9
earth_dur = 7.0
bridge_dur = 2.5
outro_dur = 32.0
total_dur = main_dur + earth_dur + bridge_dur + outro_dur
speech_end = main_dur + earth_dur

fc_lf = ";\n".join([
    f"[1:a]atrim=0:{earth_at:.3f},aresample=48000,aformat=channel_layouts=stereo,asetpts=PTS-STARTPTS[ap1]",
    f"[2:a]aresample=48000,aformat=channel_layouts=stereo,asetpts=PTS-STARTPTS[ape]",
    f"[1:a]atrim={earth_at:.3f}:{main_dur:.3f},aresample=48000,aformat=channel_layouts=stereo,asetpts=PTS-STARTPTS[ap2]",
    f"[ap1][ape][ap2]concat=n=3:v=0:a=1,loudnorm=I=-16:TP=-1.5:LRA=11,apad=whole_dur={total_dur:.2f}[avoice]",
    f"[3:a]aresample=48000,atrim=0:{total_dur:.2f},asetpts=PTS-STARTPTS,"
    f"volume='if(between(t,{earth_at:.2f},{earth_at + earth_dur:.2f}),0.05,if(lt(t,{speech_end:.2f}),0.11,if(lt(t,{speech_end + bridge_dur:.2f}),0.22,0.45)))':eval=frame,"
    f"afade=t=in:st=0:d=1.5,afade=t=out:st={total_dur - 2.0:.2f}:d=2.0[abgm]",
    "[avoice][abgm]amix=inputs=2:duration=first:dropout_transition=2:normalize=0[afinal]"
])

cmd_lf = [
    FFMPEG, "-y",
    "-i", str(lf_in),
    "-i", str(ENH_MP3),
    "-i", str(EARTH_CUT),
    "-i", str(BGM_PATH),
    "-filter_complex", fc_lf,
    "-map", "0:v:0", "-map", "[afinal]",
    "-c:v", "copy",
    "-c:a", "aac", "-b:a", "192k",
    "-shortest", "-movflags", "+faststart",
    str(lf_tmp)
]
res = subprocess.run(cmd_lf, capture_output=True, text=True, encoding="utf-8", errors="replace")
if res.returncode != 0:
    print("LF SWAP ERR:\n", res.stderr[-1500:])
    raise SystemExit(res.returncode)
shutil.move(str(lf_tmp), str(lf_in))
print(f"LONGFORM AUDIO SWAPPED: {lf_in} ({lf_in.stat().st_size / (1024*1024):.2f} MB)")

# 2) Swap audio in 0791_shorts.mp4 with -c:v copy (instant, lossless video!)
sh_in = OUT / "0791_shorts.mp4"
sh_tmp = OUT / "0791_shorts_enhanced_tmp.mp4"

clips = PLAN["shorts_clips"]
fc_sh = []
a_labs = []
t_cur = 0.0
for i, c in enumerate(clips):
    dur = c["end"] - c["start"]
    if c["source"] == "main":
        fc_sh.append(
            f"[1:a]atrim={c['start']:.3f}:{c['end']:.3f},aresample=48000,aformat=channel_layouts=stereo,"
            f"asetpts=PTS-STARTPTS,afade=t=in:st=0:d=0.08,afade=t=out:st={max(0, dur - 0.08):.3f}:d=0.08[sa{i}]"
        )
    else:
        fc_sh.append(f"anullsrc=r=48000:cl=stereo,atrim=0:{dur:.3f},asetpts=PTS-STARTPTS[sa{i}]")
    a_labs.append(f"[sa{i}]")
    t_cur += dur

fc_sh.append(f"{''.join(a_labs)}concat=n={len(clips)}:v=0:a=1,loudnorm=I=-16:TP=-1.5:LRA=11[svoice]")
fc_sh.append(f"[2:a]aresample=48000,atrim=0:{t_cur:.3f},asetpts=PTS-STARTPTS,volume=0.14,afade=t=out:st={t_cur - 1.5:.2f}:d=1.5[sbgm]")
fc_sh.append("[svoice][sbgm]amix=inputs=2:duration=first:normalize=0[safinal]")

cmd_sh = [
    FFMPEG, "-y",
    "-i", str(sh_in),
    "-i", str(ENH_MP3),
    "-i", str(BGM_PATH),
    "-filter_complex", ";\n".join(fc_sh),
    "-map", "0:v:0", "-map", "[safinal]",
    "-c:v", "copy",
    "-c:a", "aac", "-b:a", "192k",
    "-shortest", "-movflags", "+faststart",
    str(sh_tmp)
]
res2 = subprocess.run(cmd_sh, capture_output=True, text=True, encoding="utf-8", errors="replace")
if res2.returncode != 0:
    print("SH SWAP ERR:\n", res2.stderr[-1500:])
    raise SystemExit(res2.returncode)
shutil.move(str(sh_tmp), str(sh_in))
print(f"SHORTS AUDIO SWAPPED: {sh_in} ({sh_in.stat().st_size / (1024*1024):.2f} MB)")
print("ALL AUDIO SWAPS COMPLETED SUCCESSFULLY!")
