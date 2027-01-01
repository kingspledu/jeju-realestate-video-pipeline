import json
from pathlib import Path
from faster_whisper import WhisperModel

BASE = Path(r".")
ENH_MP3 = BASE / "assets" / "0791_voice_enhanced_adobe.mp3"
OUT_JSON = BASE / "assets" / "word_timestamps.json"

model = WhisperModel("small", device="cpu", compute_type="int8")
segments, _ = model.transcribe(str(ENH_MP3), language="ko", word_timestamps=True, vad_filter=True)

data = []
for seg in segments:
    words = [{"w": w.word.strip(), "s": round(w.start, 2), "e": round(w.end, 2)} for w in (seg.words or [])]
    item = {"s": round(seg.start, 2), "e": round(seg.end, 2), "text": seg.text.strip(), "words": words}
    data.append(item)
    print(f"[{item['s']:6.2f} -> {item['e']:6.2f}] {item['text']}")

OUT_JSON.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
print(f"SAVED {len(data)} segments to {OUT_JSON}")
