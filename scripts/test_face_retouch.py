import subprocess
from pathlib import Path
import cv2
import numpy as np
from PIL import Image
import imageio_ffmpeg

BASE = Path(r".")
RAW = r"./input/main_clip.mp4"
OUT = BASE / "output"
ASSETS = BASE / "assets"
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()

# Extract 2 clean frames of Director Kim
for idx, ts in [(1, "12.0"), (2, "42.0")]:
    p = ASSETS / f"kim_raw_{idx}.jpg"
    subprocess.run([FFMPEG, "-y", "-ss", ts, "-i", RAW, "-frames:v", "1", "-update", "1", str(p)], capture_output=True, check=True)


def find_face_box_by_skin(bgr: np.ndarray):
    """Fast, flicker-free face ROI finder using largest YCrCb skin cluster in upper-center frame."""
    h, w = bgr.shape[:2]
    # Search upper-center region where Kim stands (0..62% height, 20..80% width)
    sx0, sy0, sx1, sy1 = int(w * 0.20), int(h * 0.02), int(w * 0.80), int(h * 0.65)
    sub = bgr[sy0:sy1, sx0:sx1]
    ycrcb = cv2.cvtColor(sub, cv2.COLOR_BGR2YCrCb)
    skin = cv2.inRange(ycrcb, np.array([45, 132, 82]), np.array([250, 178, 130]))
    skin = cv2.morphologyEx(skin, cv2.MORPH_OPEN, np.ones((7, 7), np.uint8))
    skin = cv2.morphologyEx(skin, cv2.MORPH_CLOSE, np.ones((19, 19), np.uint8))
    num, labels, stats, _ = cv2.connectedComponentsWithStats(skin)
    if num <= 1:
        return None
    # Pick largest skin blob (exclude background 0)
    best = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    if stats[best, cv2.CC_STAT_AREA] < 8000:
        return None
    bx = sx0 + int(stats[best, cv2.CC_STAT_LEFT])
    by = sy0 + int(stats[best, cv2.CC_STAT_TOP])
    bw = int(stats[best, cv2.CC_STAT_WIDTH])
    bh = int(stats[best, cv2.CC_STAT_HEIGHT])
    return (bx, by, bw, bh)


def retouch_frame_10yr(bgr: np.ndarray) -> np.ndarray:
    """
    Ultra-natural 10-year younger broadcast beauty (Frequency Separation + Skin-Only Mask + Eye/Glasses Protection):
    - Locates face ROI cleanly via YCrCb skin cluster
    - Builds precise YCrCb skin mask excluding eyes, eyebrows, glasses frames, hair, mouth edges
    - Applies dual-scale Frequency Separation (lifts deep nasolabial/under-eye shadows + smooths fine lines while keeping natural skin micro-texture!)
    - Gently brightens & warms complexion (+10yr youthful vitality, zero plastic look)
    - Preserves 100% razor sharpness on eyes, glasses, hair, and background!
    """
    h, w = bgr.shape[:2]
    box = find_face_box_by_skin(bgr)
    if box is None:
        return bgr

    fx, fy, fw, fh = box
    # Expand ROI slightly around face
    pad_x = int(fw * 0.18)
    pad_top = int(fh * 0.18)
    pad_bot = int(fh * 0.22)
    x0 = max(0, fx - pad_x)
    y0 = max(0, fy - pad_top)
    x1 = min(w, fx + fw + pad_x)
    y1 = min(h, fy + fh + pad_bot)

    roi = bgr[y0:y1, x0:x1].copy()
    rh, rw = roi.shape[:2]

    # 1) Precise YCrCb skin mask
    ycrcb = cv2.cvtColor(roi, cv2.COLOR_BGR2YCrCb)
    skin = cv2.inRange(ycrcb, np.array([45, 130, 82]), np.array([250, 178, 132]))

    # Soft elliptical face weight so retouching fades seamlessly at edges
    ell = np.zeros((rh, rw), dtype=np.float32)
    cv2.ellipse(ell, (rw // 2, int(rh * 0.48)), (int(rw * 0.44), int(rh * 0.46)), 0, 0, 360, 1.0, -1)
    ell = cv2.GaussianBlur(ell, (51, 51), 0)

    # 2) Protect ONLY genuine high-contrast features (black glasses rims, eyes, eyebrows, hair) — NOT skin wrinkles!
    roi_gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
    gx = cv2.Sobel(roi_gray, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(roi_gray, cv2.CV_32F, 0, 1, ksize=3)
    edge_mag = np.sqrt(gx * gx + gy * gy)
    edge_protect = np.clip(1.0 - (edge_mag / 195.0), 0.0, 1.0)
    edge_protect = cv2.GaussianBlur(edge_protect, (7, 7), 0)

    # Protect eyes/eyebrows/glasses horizontal band (keep eyes & frames 100% crisp, allow forehead & under-eye/cheeks to rejuvenate!)
    eye_band = np.ones((rh, rw), dtype=np.float32)
    ey0, ey1 = int(rh * 0.30), int(rh * 0.42)
    ex0, ex1 = int(rw * 0.18), int(rw * 0.82)
    eye_band[ey0:ey1, ex0:ex1] = 0.12
    eye_band = cv2.GaussianBlur(eye_band, (21, 21), 0)

    skin_f = cv2.GaussianBlur(skin.astype(np.float32) / 255.0, (19, 19), 0)
    mask = np.clip(skin_f * ell * edge_protect * eye_band, 0.0, 1.0)
    mask_3 = mask[:, :, None]

    # 3) Pro 10-year rejuvenation: Wrinkle-Valley Lift + Dual-Scale Frequency Separation
    smooth_strong = cv2.bilateralFilter(roi, d=19, sigmaColor=85, sigmaSpace=55)
    smooth_strong = cv2.bilateralFilter(smooth_strong, d=15, sigmaColor=70, sigmaSpace=45)
    # Soft wrinkle-valley lift (fills dark crease valleys like forehead frown & nasolabial without blurring pores)
    wide_blur = cv2.GaussianBlur(roi.astype(np.float32), (35, 35), 0)
    valley_lifted = np.maximum(smooth_strong.astype(np.float32), wide_blur * 0.97)
    rejuv_base = smooth_strong.astype(np.float32) * 0.55 + valley_lifted * 0.45

    # Restore 22% of natural fine pore micro-texture so skin looks 100% human, never plastic!
    low_base = cv2.GaussianBlur(roi.astype(np.float32), (9, 9), 0)
    high_tex = np.clip(roi.astype(np.float32) - low_base, -18, 18)
    rejuv = np.clip(rejuv_base + high_tex * 0.22, 0, 255)

    # 4) Youthful complexion lift (+healthy luminance & warm clarity)
    rejuv_lab = cv2.cvtColor(rejuv.astype(np.uint8), cv2.COLOR_BGR2LAB).astype(np.float32)
    L = rejuv_lab[:, :, 0]
    L_lifted = L + (1.0 - L / 255.0) * 19.0
    rejuv_lab[:, :, 0] = np.clip(L_lifted, 0, 255)
    rejuv_lab[:, :, 1] = np.clip(rejuv_lab[:, :, 1] + 2.0, 0, 255)
    rejuv_lab[:, :, 2] = np.clip(rejuv_lab[:, :, 2] + 1.2, 0, 255)
    rejuv_bgr = cv2.cvtColor(rejuv_lab.astype(np.uint8), cv2.COLOR_LAB2BGR).astype(np.float32)

    blended = roi.astype(np.float32) * (1.0 - mask_3 * 0.94) + rejuv_bgr * (mask_3 * 0.94)

    # Subtle crispness boost on eyes/glasses so eyes sparkle cleanly!
    blur_eye = cv2.GaussianBlur(blended, (5, 5), 0)
    eye_sharp = np.clip(blended + (blended - blur_eye) * 0.45, 0, 255)
    inv_eye = (1.0 - eye_band)[:, :, None] * ell[:, :, None]
    final_roi = np.clip(blended * (1.0 - inv_eye * 0.6) + eye_sharp * (inv_eye * 0.6), 0, 255).astype(np.uint8)

    out = bgr.copy()
    out[y0:y1, x0:x1] = final_roi
    return out


pairs = []
for idx in [1, 2]:
    img = cv2.cvtColor(np.array(Image.open(ASSETS / f"kim_raw_{idx}.jpg").convert("RGB")), cv2.COLOR_RGB2BGR)
    ret = retouch_frame_10yr(img)
    b_crop = img[0:760, 480:1240]
    a_crop = ret[0:760, 480:1240]
    pairs.append((cv2.resize(b_crop, (640, 640)), cv2.resize(a_crop, (640, 640))))

grid = np.zeros((1280, 1280, 3), dtype=np.uint8)
grid[0:640, 0:640] = pairs[0][0]
grid[0:640, 640:1280] = pairs[0][1]
grid[640:1280, 0:640] = pairs[1][0]
grid[640:1280, 640:1280] = pairs[1][1]

# Save via PIL (Unicode-safe)
Image.fromarray(cv2.cvtColor(grid, cv2.COLOR_BGR2RGB)).save(OUT / "face_10yr_compare.jpg", quality=93)
print("SAVED:", OUT / "face_10yr_compare.jpg")
