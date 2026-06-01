import os
import json
import threading
import uuid
from flask import Flask, request, jsonify, send_file
from flask_cors import CORS
import yt_dlp

app = Flask(__name__)
CORS(app)

DOWNLOAD_DIR = os.path.join(os.path.dirname(__file__), "downloads")
os.makedirs(DOWNLOAD_DIR, exist_ok=True)

# job store: job_id -> { status, progress, title, filename, error }
jobs = {}


def progress_hook(job_id):
    def hook(d):
        if d["status"] == "downloading":
            raw = d.get("_percent_str", "0%").strip().replace("%", "")
            try:
                pct = float(raw)
            except ValueError:
                pct = 0
            jobs[job_id]["progress"] = round(pct)
            jobs[job_id]["status"] = "downloading"
            jobs[job_id]["speed"] = d.get("_speed_str", "")
            jobs[job_id]["eta"] = d.get("_eta_str", "")
        elif d["status"] == "finished":
            jobs[job_id]["progress"] = 100
            jobs[job_id]["status"] = "processing"
    return hook


def do_download(job_id, url, quality, with_subs, sub_langs):
    try:
        fmt_map = {
            "best": "best",
            "1080": "best[height<=1080]",
            "720": "best[height<=720]",
            "480": "best[height<=480]",
            "audio": "bestaudio/best",
        }

        ydl_opts = {
            "outtmpl": os.path.join(DOWNLOAD_DIR, "%(title)s.%(ext)s"),
            "format": fmt_map.get(quality, "best"),
            "progress_hooks": [progress_hook(job_id)],
            "quiet": False,
            "no_warnings": False,
        }

        if quality == "audio":
            ydl_opts["postprocessors"] = [{
                "key": "FFmpegExtractAudio",
                "preferredcodec": "mp3",
                "preferredquality": "192",
            }]

        if with_subs:
            ydl_opts["writesubtitles"] = True
            ydl_opts["writeautomaticsub"] = True
            ydl_opts["subtitleslangs"] = sub_langs if sub_langs else ["en"]
            ydl_opts["subtitlesformat"] = "srt"

        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=True)
            title = info.get("title", "video")
            ext = "mp3" if quality == "audio" else "mp4"
            # Use yt-dlp's prepare_filename to get the exact downloaded filename
            filename = ydl.prepare_filename(info)
            # Extract just the filename from the path
            filename = os.path.basename(filename)
            # Replace the extension if audio
            if quality == "audio":
                filename = os.path.splitext(filename)[0] + ".mp3"

            jobs[job_id]["status"] = "done"
            jobs[job_id]["title"] = title
            jobs[job_id]["filename"] = filename
            jobs[job_id]["ext"] = ext
    except Exception as e:
        jobs[job_id]["status"] = "error"
        jobs[job_id]["error"] = str(e)


@app.route("/api/info", methods=["POST"])
def get_info():
    data = request.json
    url = data.get("url", "")
    try:
        with yt_dlp.YoutubeDL({"quiet": True, "skip_download": True}) as ydl:
            info = ydl.extract_info(url, download=False)
            return jsonify({
                "title": info.get("title"),
                "channel": info.get("uploader"),
                "duration": info.get("duration"),
                "thumbnail": info.get("thumbnail"),
                "view_count": info.get("view_count"),
                "subtitles": list(info.get("subtitles", {}).keys()),
                "automatic_captions": list(info.get("automatic_captions", {}).keys()),
            })
    except Exception as e:
        return jsonify({"error": str(e)}), 400


@app.route("/api/download", methods=["POST"])
def start_download():
    data = request.json
    url = data.get("url", "")
    quality = data.get("quality", "best")
    with_subs = data.get("with_subs", True)
    sub_langs = data.get("sub_langs", ["en"])

    job_id = str(uuid.uuid4())[:8]
    jobs[job_id] = {"status": "queued", "progress": 0, "title": "", "filename": None, "error": None, "speed": "", "eta": ""}

    t = threading.Thread(target=do_download, args=(job_id, url, quality, with_subs, sub_langs), daemon=True)
    t.start()

    return jsonify({"job_id": job_id})


@app.route("/api/status/<job_id>")
def job_status(job_id):
    job = jobs.get(job_id)
    if not job:
        return jsonify({"error": "Not found"}), 404
    return jsonify(job)


@app.route("/api/download-file/<job_id>")
def download_file(job_id):
    job = jobs.get(job_id)
    if not job or job["status"] != "done":
        return jsonify({"error": "Not ready"}), 400
    filepath = os.path.join(DOWNLOAD_DIR, job["filename"])
    if not os.path.exists(filepath):
        return jsonify({"error": "File not found"}), 404
    return send_file(filepath, as_attachment=True)


@app.route("/api/subtitle-files/<job_id>")
def subtitle_files(job_id):
    job = jobs.get(job_id)
    if not job or not job.get("title"):
        return jsonify({"files": []})
    subs = []
    for f in os.listdir(DOWNLOAD_DIR):
        if f.endswith(".srt") or f.endswith(".vtt"):
            subs.append(f)
    return jsonify({"files": subs})


@app.route("/api/download-sub/<filename>")
def download_sub(filename):
    filepath = os.path.join(DOWNLOAD_DIR, filename)
    if not os.path.exists(filepath):
        return jsonify({"error": "Not found"}), 404
    return send_file(filepath, as_attachment=True)


@app.route("/api/list-downloads")
def list_downloads():
    """List all downloaded files with their sizes"""
    try:
        files = []
        for f in os.listdir(DOWNLOAD_DIR):
            filepath = os.path.join(DOWNLOAD_DIR, f)
            if os.path.isfile(filepath):
                size = os.path.getsize(filepath)
                files.append({"name": f, "size": size, "size_mb": round(size / (1024*1024), 2)})
        return jsonify({"files": sorted(files, key=lambda x: x["name"])})
    except Exception as e:
        return jsonify({"error": str(e)}), 400


@app.route("/api/transfer-files", methods=["POST"])
def transfer_files():
    """Transfer/copy files to a destination folder"""
    data = request.json
    dest_path = data.get("destination", "").strip()
    files_to_transfer = data.get("files", [])
    
    if not dest_path:
        return jsonify({"error": "Destination path is required"}), 400
    
    if not os.path.isdir(dest_path):
        return jsonify({"error": f"Destination folder not found: {dest_path}"}), 400
    
    try:
        transferred = []
        errors = []
        
        for filename in files_to_transfer:
            # Validate filename (prevent path traversal)
            if ".." in filename or filename.startswith("/") or filename.startswith("\\"):
                errors.append({"file": filename, "error": "Invalid filename"})
                continue
            
            src = os.path.join(DOWNLOAD_DIR, filename)
            if not os.path.exists(src):
                errors.append({"file": filename, "error": "File not found"})
                continue
            
            try:
                import shutil
                dest = os.path.join(dest_path, filename)
                shutil.copy2(src, dest)
                transferred.append(filename)
            except Exception as e:
                errors.append({"file": filename, "error": str(e)})
        
        return jsonify({
            "transferred": transferred,
            "errors": errors,
            "total": len(files_to_transfer),
            "success_count": len(transferred)
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 400


if __name__ == "__main__":
    print("\n🎬  YT Downloader backend running at http://localhost:5577\n")
    app.run(host="0.0.0.0", port=5577, debug=False)
