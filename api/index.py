from flask import Flask, request, Response
from flask_cors import CORS
import requests
import json
import time
import random
import uuid
from io import BytesIO
app = Flask(__name__)
CORS(app)
DREAMAI_BASE_URL = "https://www.dreamai.art"
MAGICSTUDIO_API_URL = "https://ai-api.magicstudio.com/api/ai-art-generator"
MAGICSTUDIO_CLIENT_ID = "pSgX7WgjukXCBoYwDM8G8GLnRRkvAoJlqa5eAVvj95o"
def generate_device_id():
    chars = "abcdefghijklmnopqrstuvwxyz0123456789"
    return "".join(random.choices(chars, k=8)) + "-" + "".join(random.choices(chars, k=8))
def upload_to_imagengeneral(image_bytes, extension="png"):
    try:
        files = {'file': (f'image.{extension}', BytesIO(image_bytes), f'image/{extension}')}
        res = requests.post("https://tmpfiles.org/api/v1/upload", files=files, timeout=30)
        if res.status_code == 200:
            data = res.json()
            if data.get('status') == 'success' and data.get('data', {}).get('url'):
                return data['data']['url'].replace('tmpfiles.org/', 'tmpfiles.org/dl/')
        return None
    except: return None
def download_image(url):
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"}
    res = requests.get(url, headers=headers, timeout=20)
    res.raise_for_status()
    c_type = res.headers.get("Content-Type", "image/jpeg").split(";")[0].strip().lower()
    ext = {"image/jpeg": "jpeg", "image/jpg": "jpeg", "image/png": "png", "image/webp": "webp"}.get(c_type, "jpeg")
    return res.content, c_type, ext
@app.route("/", methods=["GET"])
def info():
    return Response(json.dumps({
        "create": "/create?prompt=a river at sunset with misty mountains",
        "edit": "/edit?prompt=make it night&url=https://images.unsplash.com/photo-1506744038136-46273834b3fb"
    }, indent=2), status=200, mimetype="application/json")
@app.route("/create", methods=["GET"])
def create_image():
    prompt = request.args.get("prompt")
    if not prompt:
        return Response(json.dumps({"success": False, "message": "Missing parameter: prompt"}, indent=2), status=400, mimetype="application/json")
    try:
        headers = {"User-Agent": "Mozilla/5.0", "Origin": "https://magicstudio.com", "Referer": "https://magicstudio.com/es/ai-art-generator/"}
        data = {"prompt": prompt, "output_format": "bytes", "user_profile_id": "null", "anonymous_user_id": str(uuid.uuid4()), "request_timestamp": str(time.time()), "user_is_subscribed": "false", "client_id": MAGICSTUDIO_CLIENT_ID}
        res = requests.post(MAGICSTUDIO_API_URL, headers=headers, data=data, timeout=60)
        res.raise_for_status()
        final_url = upload_to_imagengeneral(res.content, "png")
        return Response(json.dumps({"success": True, "action": "create", "prompt": prompt, "image_url": final_url}, ensure_ascii=False, indent=2), status=200, mimetype="application/json")
    except Exception as e:
        return Response(json.dumps({"success": False, "message": str(e)}, indent=2), status=500, mimetype="application/json")
@app.route("/edit", methods=["GET"])
def edit_image():
    prompt = request.args.get("prompt")
    image_url = request.args.get("url")
    if not prompt and not image_url:
        return Response(json.dumps({"success": False, "message": "Missing parameters: prompt, url"}, indent=2), status=400, mimetype="application/json")
    if not prompt:
        return Response(json.dumps({"success": False, "message": "Missing parameter: prompt"}, indent=2), status=400, mimetype="application/json")
    if not image_url:
        return Response(json.dumps({"success": False, "message": "Missing parameter: url"}, indent=2), status=400, mimetype="application/json")
    try:
        img_content, c_type, ext = download_image(image_url)
        headers = {"User-Agent": "Mozilla/5.0", "X-Device-ID": generate_device_id(), "Content-Type": "application/json"}
        session = requests.Session()
        up_res = session.post(f"{DREAMAI_BASE_URL}/api/generate-upload-url", headers=headers, json={"contentType": c_type, "extension": ext}, timeout=15).json()
        session.put(up_res["uploadUrl"], headers={"Content-Type": c_type}, data=img_content, timeout=30)
        edit_res = session.post(f"{DREAMAI_BASE_URL}/api/image-edit", headers=headers, json={"images": [up_res["publicUrl"]], "prompt": prompt, "highQuality": False}, timeout=30).json()
        edited_url = None
        if edit_res.get("editedImage"):
            edited_url = edit_res["editedImage"]
        elif edit_res.get("taskId"):
            for _ in range(60):
                time.sleep(1)
                status = session.post(f"{DREAMAI_BASE_URL}/api/check-image-status", headers=headers, json={"taskId": edit_res["taskId"]}, timeout=15).json()
                if status.get("status") == "completed":
                    edited_url = status.get("image_url") or (status.get("image_urls")[0] if status.get("image_urls") else None)
                    break
        if edited_url:
            final_content, _, final_ext = download_image(edited_url)
            final_url = upload_to_imagengeneral(final_content, final_ext)
            return Response(json.dumps({"success": True, "action": "edit", "prompt": prompt, "image_url": final_url}, ensure_ascii=False, indent=2), status=200, mimetype="application/json")
        return Response(json.dumps({"success": False, "message": "Edit failed"}, indent=2), status=500, mimetype="application/json")
    except Exception as e:
        return Response(json.dumps({"success": False, "message": str(e)}, indent=2), status=500, mimetype="application/json")
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
