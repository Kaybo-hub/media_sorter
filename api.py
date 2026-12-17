from pathlib import Path
import threading
from flask import Flask, jsonify, render_template, request, send_from_directory
from tkinter import Tk, filedialog
import face_sorter
import uuid
import os
import semantic_search

api = Flask(__name__)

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

media_filetypes = [('Media Files', ('*.png *.jpg *.jpeg *.jpe *.webp *.tiff *.bmp *.dib *.hdr *.pic *.jfif *.mp4 *.mov *.avi *.mkv *.webm *.flv *.wmv *.asf'))]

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

@api.route('/')
def index():
    return render_template("index.html")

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
                    items.append({"src": f"/outputs/{folder.name}/{f.name}", "type": "video"})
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
    

if __name__ == '__main__':
    api.run(debug=True, use_reloader=False)
