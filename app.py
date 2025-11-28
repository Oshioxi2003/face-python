import time, cv2, numpy as np, mediapipe as mp, face_recognition, requests, os, json, urllib.request, glob
from ultralytics import YOLO
from collections import deque
from io import BytesIO
from flask import Flask, render_template, request, jsonify, send_from_directory
from flask_cors import CORS
from detector import analyze_frame

app = Flask(__name__)

CORS(app, resources={
    r"/*": {
        "origins": "*",
        "methods": ["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        "allow_headers": ["Content-Type", "Authorization", "X-Requested-With"],
        "supports_credentials": True
    }
})

LOG_DIR = "violations"
os.makedirs(LOG_DIR, exist_ok=True)
LATEST_JSON = os.path.join(LOG_DIR, "latest.json")
LATEST_IMG = os.path.join(LOG_DIR, "latest.jpg")

_attempt_last_frame_time = {}
_user_avatar_loaded = {}
CAMERA_TIMEOUT = 30.0

@app.route('/')
def index():
    return render_template('monitor.html')


@app.route('/analyze', methods=['POST'])
def analyze():
    global _attempt_last_frame_time, _user_avatar_loaded
    
    frame_file = request.files.get('frame')
    user_id = request.form.get('user_id')
    exam_id = request.form.get('exam_id')
    attempt_id = request.form.get('attempt_id')
    avatar_url = request.form.get('avatar_path')

    current_time = time.time()
    
    if attempt_id:
        _attempt_last_frame_time[attempt_id] = current_time

    if not frame_file:
        if attempt_id and attempt_id in _attempt_last_frame_time:
            last_time = _attempt_last_frame_time[attempt_id]
            if current_time - last_time > CAMERA_TIMEOUT:
                try:
                    data = {
                        "user_id": user_id,
                        "exam_id": exam_id,
                        "attempt_id": attempt_id,
                        "type": "camera_off",
                    }
                    laravel_urls = [
                        "http://localhost:8000/api/ai/violations",
                        "http://127.0.0.1:8000/api/ai/violations",
                        "http://host.docker.internal:8000/api/ai/violations",
                        "http://172.17.0.1:8000/api/ai/violations",
                    ]
                    
                    for laravel_url in laravel_urls:
                        try:
                            r = requests.post(
                                laravel_url,
                                data=data,
                                timeout=10
                            )
                            if r.status_code in [200, 201]:
                                print(f"✅ Log camera_off cho attempt {attempt_id} thành công: {r.status_code}")
                                break
                        except:
                            continue
                except Exception as e:
                    print(f"⚠️ Không gửi được log camera_off: {e}")
        return jsonify({"ok": False, "error": "Không nhận được frame", "camera_off": True}), 400

    npimg = np.frombuffer(frame_file.read(), np.uint8)
    frame_bgr = cv2.imdecode(npimg, cv2.IMREAD_COLOR)
    if frame_bgr is None:
        return jsonify({"ok": False, "error": "Không decode được frame"}), 400

    avatar_local = None
    if avatar_url and user_id:
        avatar_local = os.path.join(LOG_DIR, f"avatar_user_{user_id}.jpg")
        
        should_load = False
        
        if user_id not in _user_avatar_loaded or not _user_avatar_loaded[user_id]:
            should_load = True
        elif not os.path.exists(avatar_local):
            should_load = True
            _user_avatar_loaded[user_id] = False
        
        if should_load:
            try:
                if os.path.exists(avatar_local):
                    os.remove(avatar_local)
                    print(f"🗑️ Đã xóa avatar cũ: {avatar_local}")
                
                avatar_url_fixed = avatar_url
                if "localhost" in avatar_url_fixed or "127.0.0.1" in avatar_url_fixed:
                    avatar_url_fixed = avatar_url_fixed.replace("127.0.0.1", "host.docker.internal")
                    avatar_url_fixed = avatar_url_fixed.replace("localhost", "host.docker.internal")
                
                print(f"📥 Đang tải avatar từ: {avatar_url_fixed}")
                print(f"   User ID: {user_id}")
                
                urllib.request.urlretrieve(avatar_url_fixed, avatar_local)
                _user_avatar_loaded[user_id] = True
                
                if os.path.exists(avatar_local) and os.path.getsize(avatar_local) > 0:
                    print(f"✅ Đã tải avatar thành công: {avatar_local} ({os.path.getsize(avatar_local)} bytes)")
                else:
                    print(f"⚠️ Avatar file không hợp lệ: {avatar_local}")
                    avatar_local = None
                    _user_avatar_loaded[user_id] = False
            except Exception as e:
                print(f"❌ Lỗi tải avatar từ {avatar_url}: {type(e).__name__}: {e}")
                import traceback
                traceback.print_exc()
                avatar_local = None
                _user_avatar_loaded[user_id] = False
        else:
            if os.path.exists(avatar_local) and os.path.getsize(avatar_local) > 0:
                pass
            else:
                _user_avatar_loaded[user_id] = False
                avatar_local = None

    if avatar_local:
        print(f"🔍 Gửi avatar path cho analyze_frame: {avatar_local} (exists: {os.path.exists(avatar_local) if avatar_local else False})")
    else:
        print(f"⚠️ Không có avatar_local để so sánh (avatar_url: {avatar_url}, user_id: {user_id})")
    
    result = analyze_frame(frame_bgr, ref_image=avatar_local, attempt_id=attempt_id)
    
    if result.get("skip"):
        return jsonify(result)
    
    result.update({
        "user_id": user_id,
        "exam_id": exam_id,
        "attempt_id": attempt_id,
    })

    try:
        cv2.imwrite(LATEST_IMG, frame_bgr)
        with open(LATEST_JSON, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print("❌ Lỗi lưu latest:", e)

    violation_type = None
    
    if result.get("thi_ho"):
        violation_type = "impersonation"
        print(f"🚨 PHÁT HIỆN THI HỘ - User: {user_id}, Attempt: {attempt_id}")
    elif any("nhiều khuôn mặt" in n.lower() or ("phát hiện" in n.lower() and "khuôn mặt" in n.lower())
             for n in result.get("notes", [])):
        violation_type = "multiple_faces"
        print(f"👥 PHÁT HIỆN NHIỀU KHUÔN MẶT - User: {user_id}, Attempt: {attempt_id}")
    elif not result.get("ok") and result.get("error"):
        error_msg = str(result.get("error", "")).lower()
        if "không phát hiện khuôn mặt" in error_msg or "khong phat hien khuon mat" in error_msg:
            violation_type = "no_face"
            print(f"🚫 KHÔNG PHÁT HIỆN KHUÔN MẶT - User: {user_id}, Attempt: {attempt_id}")
            print(f"   Error message: {result.get('error')}")
    elif result.get("head_dir") in ("Quay trái", "Quay phải"):
        violation_type = "nhìn_ra_ngoài"
        print(f"👁️ PHÁT HIỆN NHÌN RA NGOÀI - User: {user_id}, Attempt: {attempt_id}, Hướng: {result.get('head_dir')}")
    elif result.get("eye_gaze") not in ("Thẳng", "Không rõ"):
        violation_type = "nhìn_ra_ngoài"
        print(f"👁️ PHÁT HIỆN NHÌN RA NGOÀI (liếc mắt) - User: {user_id}, Attempt: {attempt_id}, Hướng: {result.get('eye_gaze')}")
    elif result.get("mouth_open"):
        violation_type = "mouth_open"
        print(f"👄 PHÁT HIỆN HÁ MIỆNG - User: {user_id}, Attempt: {attempt_id}")
    elif result.get("static_face"):
        violation_type = "static_face"
        print(f"🖼️ PHÁT HIỆN ẢNH TĨNH - User: {user_id}, Attempt: {attempt_id}")
    elif result.get("phone"):
        violation_type = "phone_detected"
        print(f"📱 PHÁT HIỆN ĐIỆN THOẠI - User: {user_id}, Attempt: {attempt_id}")
    elif result.get("document"):
        violation_type = "document_detected"
        print(f"📄 PHÁT HIỆN TÀI LIỆU - User: {user_id}, Attempt: {attempt_id}")

    if violation_type:
        try:
            _, img_encoded = cv2.imencode(".jpg", frame_bgr, [cv2.IMWRITE_JPEG_QUALITY, 85])
            files = {"screenshot": ("frame.jpg", img_encoded.tobytes(), "image/jpeg")}
            data = {
                "user_id": str(user_id),
                "exam_id": str(exam_id),
                "attempt_id": str(attempt_id) if attempt_id else "",
                "type": str(violation_type),
            }
            
            print(f"📤 Đang gửi violation [{violation_type}] đến Laravel...")
            print(f"   Data: {data}")
            
            laravel_urls = [
                "http://localhost:8000/api/ai/violations",
                "http://127.0.0.1:8000/api/ai/violations",
                "http://host.docker.internal:8000/api/ai/violations",
                "http://172.17.0.1:8000/api/ai/violations",
            ]
            
            success = False
            last_error = None
            for laravel_url in laravel_urls:
                try:
                    r = requests.post(
                        laravel_url,
                        data=data,
                        files=files,
                        timeout=15
                    )
                    if r.status_code in [200, 201]:
                        response_data = r.json() if r.text else {}
                        print(f"✅ Gửi log [{violation_type}] sang Laravel thành công: {r.status_code} (URL: {laravel_url})")
                        print(f"   Response: {response_data}")
                        success = True
                        break
                    else:
                        print(f"⚠️ Laravel trả về status {r.status_code} (URL: {laravel_url})")
                        print(f"   Response: {r.text[:300]}")
                        last_error = f"HTTP {r.status_code}: {r.text[:100]}"
                except requests.exceptions.Timeout:
                    print(f"⏱️ Timeout khi kết nối đến {laravel_url}")
                    last_error = "Timeout"
                    continue
                except requests.exceptions.RequestException as url_error:
                    print(f"⚠️ Không kết nối được đến {laravel_url}: {type(url_error).__name__}: {url_error}")
                    last_error = str(url_error)
                    continue
            
            if not success:
                print(f"❌ Không thể gửi log [{violation_type}] sang Laravel sau khi thử tất cả URL")
                print(f"   Lỗi cuối cùng: {last_error}")
                try:
                    backup_file = os.path.join(LOG_DIR, f"violation_backup_{int(time.time())}.json")
                    with open(backup_file, "w", encoding="utf-8") as f:
                        json.dump({
                            "violation_type": violation_type,
                            "data": data,
                            "timestamp": time.time(),
                            "error": last_error
                        }, f, ensure_ascii=False, indent=2)
                    print(f"💾 Đã lưu backup violation vào: {backup_file}")
                except Exception as backup_error:
                    print(f"❌ Không thể lưu backup: {backup_error}")
                
        except Exception as e:
            print(f"❌ Lỗi khi gửi log vi phạm sang Laravel: {type(e).__name__}: {e}")
            import traceback
            traceback.print_exc()

    return jsonify(result)


@app.route('/violations/latest.jpg')
def get_latest_image():
    if os.path.exists(LATEST_IMG):
        return send_from_directory(LOG_DIR, "latest.jpg")
    return "No image", 404


@app.route('/violations/latest.json')
def get_latest_json():
    if os.path.exists(LATEST_JSON):
        with open(LATEST_JSON, "r", encoding="utf-8") as f:
            data = json.load(f)
        return jsonify(data)
    return jsonify({"ok": True, "message": "Chưa có dữ liệu"})


@app.route('/cleanup', methods=['POST'])
def cleanup():
    """
    Xóa dữ liệu của user/attempt khi thi xong
    Body: {
        "user_id": 123,
        "attempt_id": 456,  # optional
        "cleanup_avatar": true,  # có xóa avatar không
        "cleanup_tracking": true  # có xóa tracking data không
    }
    """
    global _attempt_last_frame_time, _user_avatar_loaded
    
    try:
        data = request.get_json() or {}
        user_id = data.get('user_id')
        attempt_id = data.get('attempt_id')
        cleanup_avatar = data.get('cleanup_avatar', True)
        cleanup_tracking = data.get('cleanup_tracking', True)
        
        if not user_id:
            return jsonify({"ok": False, "error": "Thiếu user_id"}), 400
        
        deleted_files = []
        deleted_count = 0
        
        if cleanup_avatar:
            avatar_file = os.path.join(LOG_DIR, f"avatar_user_{user_id}.jpg")
            if os.path.exists(avatar_file):
                try:
                    os.remove(avatar_file)
                    deleted_files.append(f"avatar_user_{user_id}.jpg")
                    deleted_count += 1
                    print(f"🗑️ Đã xóa avatar: {avatar_file}")
                except Exception as e:
                    print(f"⚠️ Không xóa được avatar: {e}")
            
            avatar_pattern = os.path.join(LOG_DIR, f"avatar_user_{user_id}_*.jpg")
            for old_avatar in glob.glob(avatar_pattern):
                try:
                    os.remove(old_avatar)
                    deleted_files.append(os.path.basename(old_avatar))
                    deleted_count += 1
                    print(f"🗑️ Đã xóa avatar cũ: {old_avatar}")
                except Exception as e:
                    print(f"⚠️ Không xóa được avatar cũ: {e}")
        
        if cleanup_tracking:
            if attempt_id and attempt_id in _attempt_last_frame_time:
                del _attempt_last_frame_time[attempt_id]
                print(f"🗑️ Đã xóa tracking cho attempt: {attempt_id}")
            
            if user_id in _user_avatar_loaded:
                del _user_avatar_loaded[user_id]
                print(f"🗑️ Đã xóa tracking avatar cho user: {user_id}")
        
        if attempt_id:
            try:
                if os.path.exists(LATEST_JSON):
                    with open(LATEST_JSON, "r", encoding="utf-8") as f:
                        latest_data = json.load(f)
                    if latest_data.get("attempt_id") == str(attempt_id):
                        if os.path.exists(LATEST_IMG):
                            os.remove(LATEST_IMG)
                            deleted_files.append("latest.jpg")
                            deleted_count += 1
                        os.remove(LATEST_JSON)
                        deleted_files.append("latest.json")
                        deleted_count += 1
                        print(f"🗑️ Đã xóa latest files cho attempt: {attempt_id}")
            except Exception as e:
                print(f"⚠️ Không xóa được latest files: {e}")
        
        return jsonify({
            "ok": True,
            "message": f"Đã xóa {deleted_count} file(s)",
            "deleted_files": deleted_files,
            "user_id": user_id,
            "attempt_id": attempt_id
        })
        
    except Exception as e:
        print(f"❌ Lỗi khi cleanup: {type(e).__name__}: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({
            "ok": False,
            "error": str(e)
        }), 500


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)

