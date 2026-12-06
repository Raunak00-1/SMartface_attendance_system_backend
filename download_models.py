"""Build ke waqt face model files download karta hai (agar maujood na ho)."""
import os
import sys
import urllib.request

MODELS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "app", "models_weights")

MODELS = [
    # (file name, url, expected size in bytes)
    (
        "face_detection_yunet.onnx",
        "https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx",
        232589,
    ),
    (
        "face_recognition_sface.onnx",
        "https://github.com/opencv/opencv_zoo/raw/main/models/face_recognition_sface/face_recognition_sface_2021dec.onnx",
        38696353,
    ),
]

os.makedirs(MODELS_DIR, exist_ok=True)

for name, url, size in MODELS:
    path = os.path.join(MODELS_DIR, name)
    if os.path.exists(path) and os.path.getsize(path) == size:
        print(f"[ok] {name} already present")
        continue
    print(f"[download] {name} ...")
    urllib.request.urlretrieve(url, path)
    got = os.path.getsize(path)
    if got != size:
        print(f"[ERROR] {name}: size {got} != expected {size}", file=sys.stderr)
        sys.exit(1)
    print(f"[ok] {name} downloaded ({got} bytes)")
