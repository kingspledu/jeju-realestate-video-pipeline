import shutil
import subprocess
from pathlib import Path
import imageio_ffmpeg

BASE = Path(r".")
OUT = BASE / "output"
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()

VF = (
    "curves=all='0/0 0.22/0.19 0.5/0.53 0.78/0.82 1/1',"
    "eq=contrast=1.06:brightness=0.015:saturation=1.20:gamma=1.02,"
    "colorbalance=rs=0.01:gs=0.01:bs=-0.01:rm=0.025:gm=0.015:bm=-0.02:rh=0.01:gh=0.015:bh=0.025,"
    "unsharp=5:5:0.35:3:3:0.0"
)

def grade_video(mp4_path: Path):
    tmp = mp4_path.with_name(mp4_path.stem + "_graded_tmp.mp4")
    cmd = [
        FFMPEG, "-y",
        "-i", str(mp4_path),
        "-vf", VF,
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-pix_fmt", "yuv420p",
        "-c:a", "copy",
        "-movflags", "+faststart",
        str(tmp),
    ]
    print(f"Color grading {mp4_path.name}...")
    res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if res.returncode != 0:
        print("GRADE ERR:\n", res.stderr[-1500:])
        raise SystemExit(res.returncode)
    shutil.move(str(tmp), str(mp4_path))
    print(f"DONE: {mp4_path.name} ({mp4_path.stat().st_size / (1024*1024):.2f} MB)")

def grade_thumbnail():
    th = OUT / "0791_thumbnail.jpg"
    tmp = OUT / "0791_thumbnail_graded_tmp.jpg"
    subprocess.run([
        FFMPEG, "-y", "-i", str(th), "-vf", VF, "-q:v", "2", "-frames:v", "1", "-update", "1", str(tmp)
    ], check=True, capture_output=True)
    shutil.move(str(tmp), str(th))
    print(f"DONE: {th.name}")

def main():
    grade_thumbnail()
    grade_video(OUT / "0791_shorts.mp4")
    grade_video(OUT / "0791_longform.mp4")
    # Clean up tiny temp frames
    for k in ["cg_b1.jpg", "cg_a1.jpg", "cg_b2.jpg", "cg_a2.jpg", "qa_lf_1.jpg", "qa_lf_2.jpg", "qa_lf_3.jpg", "qa_lf_4.jpg"]:
        p = OUT / k
        if p.exists():
            p.unlink()
    print("ALL COLOR GRADING COMPLETED!")

if __name__ == "__main__":
    main()
