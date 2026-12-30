"""Finds reused work photos using image hashing and OpenCV feature matching."""
import hashlib
from itertools import combinations

try:
    import cv2
    import numpy as np
    CV2_AVAILABLE = True
except ImportError:
    cv2 = None
    np = None
    CV2_AVAILABLE = False
import pandas as pd
import streamlit as st

MAX_IMAGES = 40


def fingerprint(raw):
    if not CV2_AVAILABLE:
        raise RuntimeError("OpenCV is not installed. Install it with: python -m pip install opencv-python-headless")
    img = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_GRAYSCALE)
    if img is None:
        return None
    scale = min(1.0, 800 / max(img.shape))
    img = cv2.resize(img, None, fx=scale, fy=scale)
    low = cv2.dct(np.float32(cv2.resize(img, (32, 32))))[:8, :8]
    points, desc = cv2.ORB_create(1000).detectAndCompute(img, None)
    return {"md5": hashlib.md5(raw).hexdigest(), "phash": low > np.median(low), "points": points, "desc": desc}


def shared_points(a, b):
    """Feature matches that agree on one geometric transform."""
    if a["desc"] is None or b["desc"] is None:
        return 0, 0.0
    pairs = cv2.BFMatcher(cv2.NORM_HAMMING).knnMatch(a["desc"], b["desc"], k=2)
    good = [p[0] for p in pairs if len(p) == 2 and p[0].distance < 0.75 * p[1].distance]
    if len(good) < 10:
        return 0, 0.0
    src = np.float32([a["points"][m.queryIdx].pt for m in good])
    dst = np.float32([b["points"][m.trainIdx].pt for m in good])
    _, mask = cv2.estimateAffinePartial2D(src, dst, ransacReprojThreshold=4)
    inliers = int(mask.sum()) if mask is not None else 0
    return inliers, inliers / len(good)


def compare(a, b):
    if a["md5"] == b["md5"]:
        return "Exact same file"
    distance = int((a["phash"] != b["phash"]).sum())
    if distance <= 8:
        return "Near duplicate (resized or re-saved)"
    inliers, share = shared_points(a, b)
    if inliers >= 30 and share >= 0.5:
        return "Possible reuse (cropped, rotated or edited)"
    return None


def photo_panel():
    st.subheader("Check work photos for reuse")
    if not CV2_AVAILABLE:
        st.info("Photo reuse detection is an optional feature. The rest of MPLAD AI Guardian works without OpenCV.")
        st.code("python -m pip install opencv-python-headless", language="bash")
        return
    st.caption(f"Upload all photos together (up to {MAX_IMAGES}). A match is a lead to verify, not proof of fraud.")
    files = st.file_uploader("Work photos", type=["jpg", "jpeg", "png", "webp"], accept_multiple_files=True)
    if not files:
        return
    if len(files) > MAX_IMAGES:
        st.warning(f"Only the first {MAX_IMAGES} photos are checked.")
    prints = []
    for f in files[:MAX_IMAGES]:
        fp = fingerprint(f.getvalue())
        if fp is None:
            st.error(f"Could not read {f.name}")
        else:
            prints.append((f, fp))
    matches = []
    with st.spinner("Comparing photos..."):
        for (fa, a), (fb, b) in combinations(prints, 2):
            result = compare(a, b)
            if result:
                matches.append((fa, fb, result))
    if not matches:
        st.success(f"No matching photos found among {len(prints)}.")
        return
    st.warning(f"{len(matches)} matching pair(s) found.")
    st.dataframe(pd.DataFrame([{"Photo A": a.name, "Photo B": b.name, "Result": r} for a, b, r in matches]),
                 width="stretch", hide_index=True)
    for a, b, result in matches[:10]:
        left, right = st.columns(2)
        left.image(a.getvalue(), caption=a.name)
        right.image(b.getvalue(), caption=f"{b.name}: {result}")
