import time, cv2, numpy as np, mediapipe as mp, face_recognition, requests
from ultralytics import YOLO
from collections import deque
from io import BytesIO

# ========================== CONFIG ==========================
YOLO_MODEL_PATH = "yolov8n.pt"
MOUTH_THRESH = 0.012
MOTION_THRESH = 1.1
STATIC_TIME_LIMIT = 180.0
PHONE_CONF_THRESH = 0.15
DOCUMENT_CONF_THRESH = 0.15
OBJ_CONF_THRESH = 0.15
GAZE_HORIZ_LOW = 0.45
GAZE_HORIZ_HIGH = 0.55
FACE_MISMATCH_LIMIT = 1
FACE_DIST_THRESH = 0.40
FACE_MATCH_CONFIRM_COUNT = 1

# === Head turn thresholds (additional) ===
HEAD_TURN_THRESH = 0.22          # normal head turn threshold (just log)
HEAD_TURN_STRONG_THRESH = 0.30   # strong head turn threshold (suspected cheating)

# ========================== STATE ==========================
_last_gray_face = None
_last_motion_time = 0.0
_last_check_time = 0.0
_ref_encoding = None
_ref_encoding_attempt_id = None
_face_mismatch_count = 0
_face_match_count = 0
_gaze_events = deque()

# ========================== INIT ==========================
mp_face_mesh = mp.solutions.face_mesh.FaceMesh(
    static_image_mode=False, max_num_faces=2, refine_landmarks=True,
    min_detection_confidence=0.5, min_tracking_confidence=0.5
)
mp_face_detect = mp.solutions.face_detection.FaceDetection(min_detection_confidence=0.45)

try:
    yolo = YOLO(YOLO_MODEL_PATH)
except Exception as e:
    print("⚠️ Lỗi tải mô hình YOLO:", e)
    yolo = None


# ========================== HELPERS ==========================
def _to_py(x):
    if isinstance(x, (np.floating, np.float32, np.float64)): return float(x)
    if isinstance(x, (np.integer, np.int32, np.int64)): return int(x)
    if isinstance(x, (np.bool_, bool)): return bool(x)
    return x


def detect_eye_gaze_horizontal(landmarks, w, h):
    """
    Estimate horizontal gaze direction from eye and iris landmarks.
    Return (label, value) where label is Vietnamese text.
    """
    try:
        li, ri = [468, 469, 470, 471], [473, 474, 475, 476]
        le, re = [33, 133, 159, 145], [362, 263, 386, 374]

        LE = np.array([[landmarks[i].x * w, landmarks[i].y * h] for i in le])
        RE = np.array([[landmarks[i].x * w, landmarks[i].y * h] for i in re])
        LI = np.array([[landmarks[i].x * w, landmarks[i].y * h] for i in li])
        RI = np.array([[landmarks[i].x * w, landmarks[i].y * h] for i in ri])

        lc, rc = LI.mean(axis=0), RI.mean(axis=0)

        def r(e, c):
            x0, x1 = e[0][0], e[1][0]
            return (c[0] - x0) / (x1 - x0 + 1e-5)

        horiz = 1 - ((r(LE, lc) + r(RE, rc)) / 2)

        if horiz < GAZE_HORIZ_LOW:
            return "Liếc trái", horiz
        if horiz > GAZE_HORIZ_HIGH:
            return "Liếc phải", horiz
        return "Thẳng", horiz
    except:
        return "Thẳng", 0.5


# ========================== MAIN ==========================
def analyze_frame(frame_bgr, ref_image=None, attempt_id=None):
    """
    Analyze a single frame and return a dict with:
      - ok, severity (ok/warn/alert)
      - notes (Vietnamese messages)
      - mouth_open, eye_gaze, head_dir, phone, document, static_face,
        thi_ho, quay_dau_qua
    
    Args:
        frame_bgr: Frame ảnh BGR từ camera
        ref_image: Đường dẫn đến ảnh đại diện đã được phê duyệt
        attempt_id: ID của attempt để track riêng từng lần thi
    """
    global _last_gray_face, _last_motion_time, _last_check_time
    global _ref_encoding, _ref_encoding_attempt_id, _face_mismatch_count, _face_match_count

    now = time.time()
    if now - _last_check_time < 0.5:
        if ref_image is None and _ref_encoding is None:
            return {"ok": True, "skip": True}
    _last_check_time = now

    out = {"ok": True, "notes": []}

    if frame_bgr is None:
        return {"ok": False, "error": "Không đọc được frame"}

    h, w = frame_bgr.shape[:2]
    rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
    gray = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY)

    # ===== Face detection =====
    faces = mp_face_detect.process(rgb).detections
    if not faces or len(faces) == 0:
        return {
            "ok": False, 
            "error": "Không phát hiện khuôn mặt trong khung hình",
            "notes": ["🚨 Không phát hiện khuôn mặt - có thể đang che mặt"],
            "severity": "alert"
        }
    if len(faces) > 1:
        out["ok"] = False
        out["notes"].append(f"🚨 Phát hiện {len(faces)} khuôn mặt")

    # ===== Face mesh landmarks =====
    mesh = mp_face_mesh.process(rgb)
    if not mesh.multi_face_landmarks:
        return {"ok": True, "notes": ["Không rõ landmarks"], "skip": True}
    lm = mesh.multi_face_landmarks[0].landmark

    if attempt_id and _ref_encoding_attempt_id != attempt_id and _ref_encoding is None:
        _ref_encoding_attempt_id = None
        _face_mismatch_count = 0
        _face_match_count = 0
    
    if ref_image and _ref_encoding is None:
        try:
            if isinstance(ref_image, str) and not ref_image.startswith("http"):
                import os
                if not os.path.exists(ref_image):
                    print(f"⚠️ Avatar file không tồn tại: {ref_image}")
                else:
                    ref_img = face_recognition.load_image_file(ref_image)
                    enc = face_recognition.face_encodings(ref_img)
                    if len(enc):
                        _ref_encoding = enc[0]
                        _ref_encoding_attempt_id = attempt_id
                        _face_mismatch_count = 0
                        _face_match_count = 0
                        print(f"✅ Đã load và encode avatar thành công cho attempt {attempt_id} (file: {ref_image})")
                    else:
                        print(f"⚠️ Không thể encode avatar từ file: {ref_image}")
            elif isinstance(ref_image, str) and ref_image.startswith("http"):
                img_data = requests.get(ref_image, timeout=3).content
                ref_img = face_recognition.load_image_file(BytesIO(img_data))
                enc = face_recognition.face_encodings(ref_img)
                if len(enc):
                    _ref_encoding = enc[0]
                    _ref_encoding_attempt_id = attempt_id
                    _face_mismatch_count = 0
                    _face_match_count = 0
                    print(f"✅ Đã load và encode avatar thành công từ URL cho attempt {attempt_id}")
                else:
                    print(f"⚠️ Không thể encode avatar từ URL: {ref_image}")
        except Exception as e:
            print(f"⚠️ Lỗi tải/encode ảnh avatar: {type(e).__name__}: {e}")
            import traceback
            traceback.print_exc()

    out["face_compared"] = False
    out["face_match"] = False
    
    if ref_image:
        if _ref_encoding is None:
            print(f"⚠️ Có avatar path nhưng chưa có encoding: {ref_image}")
        else:
            print(f"✅ Có encoding sẵn, sẽ so sánh với avatar")
    
    if _ref_encoding is not None:
        enc_frame = face_recognition.face_encodings(rgb)
        if len(enc_frame):
            dist = face_recognition.face_distance([_ref_encoding], enc_frame[0])[0]
            out["face_compared"] = True
            out["face_distance"] = float(dist)
            
            if dist <= FACE_DIST_THRESH:
                out["face_match"] = True
                _face_match_count += 1
                if _face_mismatch_count > 0:
                    _face_mismatch_count = 0
                    print(f"✅ Khuôn mặt KHỚP với avatar (distance: {dist:.3f}, threshold: {FACE_DIST_THRESH})")
                
                if _face_match_count >= FACE_MATCH_CONFIRM_COUNT:
                    pass
            else:
                out["face_match"] = False
                _face_match_count = 0
                _face_mismatch_count += 1
                
                print(f"⚠️ Khuôn mặt KHÔNG khớp với avatar (distance: {dist:.3f}, threshold: {FACE_DIST_THRESH}, mismatch count: {_face_mismatch_count}/{FACE_MISMATCH_LIMIT})")
                
                if _face_mismatch_count >= FACE_MISMATCH_LIMIT:
                    out["thi_ho"] = True
                    out["impersonation"] = True
                    out["ok"] = False
                    out["severity"] = "alert"
                    out["notes"].append(f"🚨 PHÁT HIỆN THI HỘ: Khuôn mặt không khớp với ảnh đại diện đã phê duyệt (độ lệch: {dist:.3f}, vượt ngưỡng: {FACE_DIST_THRESH})")
                    print(f"🚨🚨🚨 PHÁT HIỆN THI HỘ NGAY LẬP TỨC! Mismatch count: {_face_mismatch_count}, Distance: {dist:.3f}, Threshold: {FACE_DIST_THRESH}")
        else:
            out["face_compared"] = False
            print("⚠️ Không detect được khuôn mặt trong frame để so sánh với avatar")
    else:
        if ref_image:
            out["notes"].append("⚠️ Chưa thể so sánh khuôn mặt với avatar (đang tải avatar...)")
            out["face_compared"] = False
            print("⚠️ Chưa có avatar encoding để so sánh (có thể đang tải avatar)")
        else:
            out["face_compared"] = False
            out["notes"].append("⚠️ Không có avatar để đối chiếu")
            print("⚠️ Không có avatar URL để so sánh")

    # ===== Mouth, head pose, gaze =====
    try:
        up, down = lm[13], lm[14]
        mouth_open = abs(up.y - down.y) > MOUTH_THRESH
    except:
        mouth_open = False

    gaze_label, _ = detect_eye_gaze_horizontal(lm, w, h)

    nose = lm[1]
    yaw = 0.5 - nose.x
    head_dir = "Thẳng"
    quay_dau_qua = False

    if yaw > HEAD_TURN_THRESH:
        head_dir = "Quay phải"
    elif yaw < -HEAD_TURN_THRESH:
        head_dir = "Quay trái"
    else:
        head_dir = "Thẳng"

    if yaw > HEAD_TURN_STRONG_THRESH or yaw < -HEAD_TURN_STRONG_THRESH:
        quay_dau_qua = True
        out["notes"].append("🚨 Quay đầu quá mức khỏi màn hình (nghi quay cóp)")

    xs, ys = [p.x * w for p in lm], [p.y * h for p in lm]
    x1, y1, x2, y2 = int(min(xs)), int(min(ys)), int(max(xs)), int(max(ys))
    face_roi = gray[y1:y2, x1:x2] if x2 > x1 and y2 > y1 else None
    mv = 0.0

    if _last_gray_face is not None and face_roi is not None:
        try:
            prev = cv2.resize(_last_gray_face, (face_roi.shape[1], face_roi.shape[0]))
            flow = cv2.calcOpticalFlowFarneback(
                prev, face_roi, None,
                0.5, 3, 15, 3, 5, 1.2, 0
            )
            mag, _ = cv2.cartToPolar(flow[..., 0], flow[..., 1])
            mv = float(np.mean(mag))
        except:
            mv = 0

    _last_gray_face = face_roi.copy() if face_roi is not None else None

    if mv > MOTION_THRESH:
        _last_motion_time = now
    static_face = (now - _last_motion_time) > STATIC_TIME_LIMIT

    phone = document = False
    detected_objects = []
    
    if yolo:
        try:
            for res in yolo.predict(frame_bgr, conf=OBJ_CONF_THRESH, verbose=False):
                for box in res.boxes:
                    cls = int(box.cls[0])
                    conf = float(box.conf[0])
                    name = res.names.get(cls, "").lower()
                    
                    detected_objects.append({"name": name, "conf": conf, "cls": cls})
                    
                    phone_keywords = ["phone", "cell phone", "mobile phone", "smartphone", "screen", "tablet", "monitor", "cell", "mobile", "handset"]
                    if conf >= PHONE_CONF_THRESH and any(k in name for k in phone_keywords):
                        phone = True
                        print(f"📱 Phát hiện điện thoại: {name} (confidence: {conf:.3f})")
                    
                    document_keywords = [
                        "book", "books", "paper", "papers", "document", "documents", 
                        "page", "pages", "notebook", "notebooks", "sheet", "sheets",
                        "magazine", "magazines", "newspaper", "newspapers", "journal",
                        "textbook", "textbooks", "manual", "manuals", "guide", "guides",
                        "folder", "folders", "file", "files", "binder", "binders",
                        "envelope", "envelopes", "letter", "letters", "report", "reports"
                    ]
                    if conf >= DOCUMENT_CONF_THRESH and any(k in name for k in document_keywords):
                        document = True
                        print(f"📄 Phát hiện tài liệu: {name} (confidence: {conf:.3f})")
            
            if detected_objects and (phone or document):
                print(f"🔍 YOLO detected objects: {detected_objects[:5]}")
                
        except Exception as e:
            print(f"❌ YOLO lỗi khi detect: {type(e).__name__}: {e}")
            import traceback
            traceback.print_exc()
    else:
        print("⚠️ YOLO model không được load, không thể phát hiện tài liệu/điện thoại")
    
    if not document:
        try:
            gray_frame = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY)
            blurred = cv2.GaussianBlur(gray_frame, (5, 5), 0)
            edges = cv2.Canny(blurred, 50, 150)
            contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            
            for contour in contours:
                area = cv2.contourArea(contour)
                frame_area = frame_bgr.shape[0] * frame_bgr.shape[1]
                if area < 5000 or area > frame_area * 0.5:
                    continue
                
                peri = cv2.arcLength(contour, True)
                approx = cv2.approxPolyDP(contour, 0.02 * peri, True)
                
                if len(approx) == 4:
                    x, y, w, h = cv2.boundingRect(approx)
                    aspect_ratio = float(w) / h if h > 0 else 0
                    
                    area_ratio = area / frame_area if frame_area > 0 else 0
                    
                    if 0.4 <= aspect_ratio <= 1.5 and area_ratio > 0.02:
                        roi = gray_frame[y:y+h, x:x+w]
                        if roi.size > 0:
                            mean_brightness = np.mean(roi)
                            std_brightness = np.std(roi)
                            if mean_brightness > 140 and std_brightness < 40:
                                document = True
                                print(f"📄 Phát hiện tài liệu bằng CV (bổ sung): hình chữ nhật (area: {area:.0f}, brightness: {mean_brightness:.1f}, std: {std_brightness:.1f})")
                                break
        except Exception as e:
            pass

    # ===== Collect notes (Vietnamese text) =====
    if mouth_open:
        out["notes"].append("Há miệng / trao đổi")
    if head_dir != "Thẳng":
        out["notes"].append(f"Đầu: {head_dir}")
    if static_face:
        out["notes"].append("Ảnh tĩnh ≥3 phút")
    if phone:
        out["notes"].append("Phát hiện điện thoại / màn hình")
    if document:
        out["notes"].append("Phát hiện tài liệu / giấy tờ")

    out.update({
        "mouth_open": mouth_open,
        "eye_gaze": gaze_label,
        "head_dir": head_dir,
        "phone": phone,
        "document": document,
        "static_face": static_face,
        "thi_ho": out.get("thi_ho", False),
        "quay_dau_qua": quay_dau_qua,
        "notes": out["notes"],
    })

    severity = "ok"
    ok = True

    if out["thi_ho"] or out["quay_dau_qua"]:
        severity = "alert"
        ok = False
    elif len(out["notes"]) > 0:
        severity = "warn"
        ok = False

    out["ok"] = ok
    out["severity"] = severity

    return {k: _to_py(v) for k, v in out.items()}
