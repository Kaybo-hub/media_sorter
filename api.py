from pathlib import Path
import threading
from flask import Flask, jsonify, render_template, request, send_file, send_from_directory, Response
from tkinter import Tk, filedialog
import face_sorter
import uuid
import os
import semantic_search
import hashlib
import mimetypes
from werkzeug.utils import safe_join
import traceback

api = Flask(__name__, static_folder="frontend/dist/assets", static_url_path="/assets")

source = ""
destination = ""
media = ""

jobs = {}
jobs_lock = threading.Lock()
dialogue_open = False
dialogue_lock = threading.Lock()
active_job = None
active_job_lock = threading.Lock()
current_output_dir = None
output_dir_lock = threading.Lock()
search_dir = None

# Windows can map some extensions to the wrong type, which makes browsers download instead of display
for ext, mime in {
    ".webp": "image/webp", ".avif": "image/avif", ".jfif": "image/jpeg", ".jpe": "image/jpeg",
    ".mp4": "video/mp4", ".m4v": "video/x-m4v", ".webm": "video/webm",
    ".mkv": "video/x-matroska", ".mov": "video/quicktime",
}.items():
    mimetypes.add_type(mime, ext)

video_filetypes = [('Video Files', ('*.mp4 *.mov *.avi *.mkv *.webm *.flv *.wmv *.asf *.m4v'))]
media_filetypes = [('Media Files', ('*.png *.jpg *.jpeg *.jpe *.webp *.tiff *.bmp *.dib *.hdr *.pic *.jfif *.mp4 *.mov *.avi *.mkv *.webm *.flv *.wmv *.asf'))]
media_files = {}   # token -> path of videos returned by a search

def create_job():
    """Register a new job and return its ID."""
    job_id = str(uuid.uuid4())
    with jobs_lock:
        jobs[job_id] = {
            "progress": 0,
            "total": 0,
            "status": "pending",   # pending -> running or cancelled -> done / error
            "error": None,
            "filename": "",
            "cancelled": False,
        }
    return job_id


def update_job(job_id, **fields):
    """Merge new fields into a job's state."""
    with jobs_lock:
        if job_id in jobs:
            jobs[job_id].update(fields)


def get_job(job_id):
    """Read a snapshot of a job's current state."""
    with jobs_lock:
        return jobs.get(job_id, {}).copy()

def register_media(path):
    token = hashlib.md5(str(path).encode()).hexdigest()
    media_files[token] = str(path)
    return token
    
def Tk_dialogue_filepath(result_list):
    root = Tk()
    root.withdraw()
    root.attributes('-topmost', True)
    selected_dir = filedialog.askdirectory()
    root.destroy()
    result_list.append(selected_dir)

def Tk_dialogue_mediapath(result_list):
    root = Tk()
    root.withdraw()
    root.attributes('-topmost', True)
    selected_dir = filedialog.askopenfilename(
        title='Select a face to find & sort',
        filetypes=media_filetypes
    )
    root.destroy()
    result_list.append(selected_dir)

def Tk_dialogue_videopath(result_list):
    root = Tk()
    root.withdraw()
    root.attributes('-topmost', True)
    selected = filedialog.askopenfilename(title='Select a video to search', filetypes=video_filetypes)
    root.destroy()
    result_list.append(selected)

def run_sort_job(job_id, source, destination, move):
    global active_job, current_output_dir
    try:
        update_job(job_id, status="running")

        def on_progress(current, total, filename):
            update_job(job_id, progress=current, total=total, filename=filename)

        def should_cancel():
            return get_job(job_id).get("cancelled", False)

        face_sorter.basic_sort(source, destination, move, 
                               on_progress=on_progress, should_cancel=should_cancel)
        
        with output_dir_lock:
            current_output_dir = destination

        job = get_job(job_id)
        update_job(job_id, status="cancelled" if job.get("cancelled") else "done")
    except Exception as e:
        update_job(job_id, status="error", error=str(e))
    finally:
        with active_job_lock:
            active_job = None

def run_find_job(job_id, query_image, search_folder, destination, move):
    global active_job, current_output_dir
    try:
        update_job(job_id, status="running")

        def on_progress(current, total, filename):
            update_job(job_id, progress=current, total=total, filename=filename)

        def should_cancel():
            return get_job(job_id).get("cancelled", False)

        face_sorter.find_sort(query_image, search_folder, destination, move, 
                              on_progress=on_progress, should_cancel=should_cancel)
        
        with output_dir_lock:
            current_output_dir = destination

        job = get_job(job_id)
        update_job(job_id, status="cancelled" if job.get("cancelled") else "done")
    except Exception as e:
        update_job(job_id, status="error", error=str(e))
    finally:
        with active_job_lock:
            active_job = None

def run_index_job(job_id, folder):
    global active_job, search_dir
    try:
        update_job(job_id, status="running")

        def on_progress(current, total, filename):
            update_job(job_id, progress=current, total=total, filename=filename)

        def should_cancel():
            return get_job(job_id).get("cancelled", False)

        semantic_search.index_folder(folder, on_progress=on_progress, should_cancel=should_cancel)

        job = get_job(job_id)
        if not job.get("cancelled"):
            search_dir = str(Path(folder).resolve())
        update_job(job_id, status="cancelled" if job.get("cancelled") else "done")
    except Exception as e:
        update_job(job_id, status="error", error=str(e))
    finally:
        with active_job_lock:
            active_job = None

def run_video_search_job(job_id, videos, query, top_n, ignore_text=False, min_score=None):
    global active_job
    try:
        update_job(job_id, status="running")

        def on_progress(current, total, filename):
            update_job(job_id, progress=current, total=total, filename=filename)

        def on_stage(stage):
            update_job(job_id, stage=stage, progress=0, total=0, filename="")

        def should_cancel():
            return get_job(job_id).get("cancelled", False)

        results = semantic_search.search_videos(
            videos, query, top_n=top_n, ignore_text=ignore_text, min_score=min_score,
            on_progress=on_progress, on_stage=on_stage, should_cancel=should_cancel,
        )
        for r in results:
            token = register_media(r["path"])
            r["src"] = f"/media/{token}"
            r["thumb"] = f"/clip-thumb/{token}?t={r['best_time']:.1f}"
        update_job(job_id, results=results)
        print(f"Video search finished: {len(results)} clips")

        job = get_job(job_id)
        update_job(job_id, status="cancelled" if job.get("cancelled") else "done")
    except Exception as e:
        traceback.print_exc()                        # shows the real error in the Flask terminal
        update_job(job_id, status="error", error=str(e))
    finally:
        with active_job_lock:
            active_job = None

def jpeg_response(data):
    if data is None:
        return jsonify({"error": "no frame"}), 404
    resp = Response(data, mimetype="image/jpeg")
    resp.headers["Cache-Control"] = "public, max-age=86400"
    return resp


@api.route('/')
def index():
    return send_from_directory("frontend/dist", "index.html")

@api.route('/pick-path')
def pick_folder():
    global dialogue_open

    with dialogue_lock:
        if dialogue_open:
            return jsonify({"path": None}), 409
        dialogue_open = True
    mode = request.args.get('mode', 'folder')  # default to folder picker
    result = []

    if mode == 'media':
           target = Tk_dialogue_mediapath
    elif mode == 'video':
        target = Tk_dialogue_videopath
    else:
        target = Tk_dialogue_filepath

    thread = threading.Thread(target=target, args=(result,))
    thread.start()
    thread.join()

    with dialogue_lock:
        dialogue_open= False

    return jsonify({"path": result[0] if result else None})

@api.route('/sort-media', methods=['POST'])
def sort_media():
    global active_job
    data = request.get_json()

    with active_job_lock:
        if active_job is not None:
            job = get_job(active_job)
            if job.get("status") in ("pending", "running"):
                return jsonify({"error": "job_already_running", "job_id": active_job}), 409
        
        job_id = create_job()
        active_job = job_id

    thread = threading.Thread(
        target=run_sort_job,
        args=(job_id, data["source"], data["destination"], data["move"]),
        daemon=True,
    )
    thread.start()
    return jsonify({"job_id": job_id})

@api.route('/find-media', methods=['POST'])
def find_media():
    global active_job
    data = request.get_json()

    with active_job_lock:
        if active_job is not None:
            job = get_job(active_job)
            if job.get("status") in ("pending", "running"):
                return jsonify({"error": "job_already_running", "job_id": active_job}), 409
            
        job_id = create_job()
        active_job = job_id

    thread = threading.Thread(
        target=run_find_job,
        args=(job_id, data["media"], data["source"], data["destination"], data["move"]),
        daemon=True,
    )
    thread.start()

    return jsonify({"job_id": job_id})

@api.route('/job-status/<job_id>')
def job_status(job_id):
    job = get_job(job_id)
    if not job:
        return jsonify({"error": "unknown job_id"}), 404
    return jsonify(job)

@api.route('/gallery')
def gallery():
    with output_dir_lock:
        output_dir = current_output_dir

    if not output_dir or not os.path.exists(output_dir):
        return jsonify({"folders": []})

    IMG_EXT = {".png", ".jpg", ".jpeg", ".jpe", ".webp", 
               ".tiff", ".bmp", ".dib", ".hdr", ".pic", ".jfif"}

    VID_EXT = {".mp4", ".mov", ".avi", ".mkv", ".webm", ".flv", ".wmv", ".asf"}

    folders = {}
    for folder in sorted(Path(output_dir).iterdir()):
        if folder.is_dir():
            items = []
            for f in sorted(folder.iterdir()):
                ext = f.suffix.lower()
                if ext in IMG_EXT:
                    items.append({"src": f"/outputs/{folder.name}/{f.name}", "type": "image"})
                elif ext in VID_EXT:
                    items.append({"src": f"/outputs/{folder.name}/{f.name}", "type": "video",
                                  "thumb": f"/outputs-thumb/{folder.name}/{f.name}"})
            if items:
                folders[folder.name] = items

    return jsonify({"folders": folders})

@api.route('/outputs/<path:filename>')
def serve_output(filename):
    with output_dir_lock:
        output_dir = current_output_dir

    if not output_dir:
        return jsonify({"error": "no output directory set"}), 404

    return send_from_directory(output_dir, filename, conditional=True)

@api.route('/cancel-job/<job_id>', methods=['POST'])
def cancel_job(job_id):
    job = get_job(job_id)
    if not job:
        return jsonify({"error": "unknown job_id"}), 404
    if job.get("status") not in ("pending", "running"):
        return jsonify({"error": "job not running"}), 409
    update_job(job_id, cancelled=True)
    return jsonify({"success": True})

@api.route('/index-folder', methods=['POST'])
def index_folder():
    global active_job
    data = request.get_json()

    with active_job_lock:
        if active_job is not None:
            job = get_job(active_job)
            if job.get("status") in ("pending", "running"):
                return jsonify({"error": "job_already_running", "job_id": active_job}), 409
        job_id = create_job()
        active_job = job_id

    threading.Thread(target=run_index_job, args=(job_id, data["source"]), daemon=True).start()
    return jsonify({"job_id": job_id})


@api.route('/search', methods=['POST'])
def search():
    data = request.get_json()
    query = (data.get("query") or "").strip()
    if not query:
        return jsonify({"error": "empty_query"}), 400

    try:
        results = semantic_search.search(
            data["source"], query,
            top_n=data.get("top_n", 50),
            threshold=data.get("threshold"),
            ignore_text=bool(data.get("ignore_text")),
        )
    except KeyError:
        return jsonify({"error": "folder_not_indexed"}), 409

    for r in results:
        r["src"] = f"/search-files/{r['rel']}"
    return jsonify({"results": results})

@api.route('/search-files/<path:filename>')
def serve_search_file(filename):
    if not search_dir:
        return jsonify({"error": "no folder indexed"}), 404
    return send_from_directory(search_dir, filename, conditional=True)

@api.route('/search-videos', methods=['POST'])
def search_videos_route():
    global active_job
    data = request.get_json()
    query = (data.get("query") or "").strip()
    if not query:
        return jsonify({"error": "empty_query"}), 400

    if data.get("video"):
        videos = [data["video"]]
    elif data.get("source"):
        videos = semantic_search.list_videos(data["source"])
    else:
        return jsonify({"error": "no_video_or_folder"}), 400
    if not videos:
        return jsonify({"error": "no_videos_found"}), 404

    with active_job_lock:
        if active_job is not None:
            job = get_job(active_job)
            if job.get("status") in ("pending", "running"):
                return jsonify({"error": "job_already_running", "job_id": active_job}), 409
        job_id = create_job()
        active_job = job_id

    threading.Thread(
        target=run_video_search_job,
        args=(job_id, videos, query, data.get("top_n", 50), 
              bool(data.get("ignore_text")), data.get("min_score")),
        daemon=True,
    ).start()
    return jsonify({"job_id": job_id})


@api.route('/media/<token>')
def serve_media(token):
    path = media_files.get(token)
    if not path or not os.path.exists(path):
        return jsonify({"error": "unknown media"}), 404
    return send_file(path, conditional=True)   # conditional enables seeking

@api.route('/clip-thumb/<token>')
def clip_thumb(token):
    path = media_files.get(token)
    if not path:
        return jsonify({"error": "unknown media"}), 404
    return jpeg_response(semantic_search.thumbnail(path, request.args.get("t", 0, type=float)))


@api.route('/outputs-thumb/<path:filename>')
def output_thumb(filename):
    with output_dir_lock:
        output_dir = current_output_dir
    path = safe_join(output_dir, filename) if output_dir else None
    if not path or not os.path.isfile(path):
        return jsonify({"error": "unknown file"}), 404
    return jpeg_response(semantic_search.thumbnail(path, 1.0))

if __name__ == '__main__':
    api.run(debug=True, use_reloader=False)
