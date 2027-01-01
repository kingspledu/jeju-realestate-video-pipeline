import subprocess
from pathlib import Path
import imageio_ffmpeg
from faster_whisper import WhisperModel

ff = imageio_ffmpeg.get_ffmpeg_exe()
out_dir = Path(r".\review")
out_dir.mkdir(parents=True, exist_ok=True)

files = [
    ("clip1_111750", r"./input/main_clip.mp4"),
    ("clip2_112156", r"./input/drone_clip.mp4"),
]

wavs = []
for name, fpath in files:
    print(f"\n=== {name}: {Path(fpath).name} ===")
    size_mb = Path(fpath).stat().st_size / (1024 * 1024)
    print(f"  Size: {size_mb:.2f} MB")
    p = subprocess.run([ff, "-i", fpath], capture_output=True, text=True, encoding="utf-8", errors="replace")
    dur = 30.0
    for line in p.stderr.splitlines():
        if any(k in line for k in ["Duration:", "Stream #", "rotate", "displaymatrix"]):
            print(" ", line.strip())
        if "Duration:" in line:
            t = line.split("Duration:")[1].split(",")[0].strip()
            h, m, s = t.split(":")
            dur = int(h) * 3600 + int(m) * 60 + float(s)

    # Contact sheet: 12 frames (4x3)
    fps_val = max(0.05, 12.0 / max(dur, 1.0))
    cs = out_dir / f"{name}_sheet.jpg"
    vf = f"fps={fps_val:.4f},scale=360:-1,drawtext=text='%{{pts\\:hms}}':x=8:y=8:fontsize=20:fontcolor=white:box=1:boxcolor=black@0.7,tile=4x3"
    subprocess.run([ff, "-y", "-i", fpath, "-vf", vf, "-frames:v", "1", "-update", "1", str(cs)], capture_output=True)

    # Extract audio wav
    wav = out_dir / f"{name}.wav"
    subprocess.run([ff, "-y", "-i", fpath, "-vn", "-ac", "1", "-ar", "16000", str(wav)], capture_output=True)
    print(f"  Duration: {dur:.2f}s | Sheet: {cs.exists()} | Wav: {wav.exists()}")
    wavs.append((name, wav))

print("\n=== Loading faster-whisper (small, int8) ===")
model = WhisperModel("small", device="cpu", compute_type="int8")

for name, wav in wavs:
    print(f"\n--- TRANSCRIPT: {name} ---")
    segments, info = model.transcribe(str(wav), language="ko", vad_filter=True)
    lines = []
    for seg in segments:
        line = f"[{seg.start:6.2f}s -> {seg.end:6.2f}s] {seg.text.strip()}"
        print(line)
        lines.append(line)
    (out_dir / f"{name}_transcript.txt").write_text("\n".join(lines), encoding="utf-8")
    if not lines:
        print("(No speech detected)")
