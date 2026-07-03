import threading
from flask import Flask, jsonify, render_template, request
from tkinter import Tk, filedialog
import face_sorter
import uuid

api = Flask(__name__)

source = ""
destination = ""
media = ""

jobs = {}
jobs_lock = threading.Lock()

media_filetypes = [('Media Files', ('*.png *.jpg *.jpeg *.jpe *.webp *.tiff *.bmp *.dib *.hdr *.pic *.jfif *.mp4 *.mov *.avi *.mkv *.webm *.flv *.wmv *.asf'))]

def create_job():
    """Register a new job and return its ID."""
    job_id = str(uuid.uuid4())
    with jobs_lock:
        jobs[job_id] = {
            "progress": 0,
            "total": 0,
            "status": "pending",   # pending -> running -> done / error
            "error": None,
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
    
def Tk_dialog_filepath(result_list):
    root = Tk()
    root.withdraw()
    root.attributes('-topmost', True)
    selected_dir = filedialog.askdirectory()
    root.destroy()
    result_list.append(selected_dir)

def Tk_dialog_mediapath(result_list):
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
    try:
        update_job(job_id, status="running")

        def on_progress(current, total):
            update_job(job_id, progress=current, total=total)

        face_sorter.basic_sort(source, destination, move, on_progress=on_progress)

        update_job(job_id, status="done")
    except Exception as e:
        update_job(job_id, status="error", error=str(e))

def run_find_job(job_id, query_image, search_folder, destination, move):
    try:
        update_job(job_id, status="running")

        def on_progress(current, total):
            update_job(job_id, progress=current, total=total)

        face_sorter.find_sort(query_image, search_folder, destination, move, on_progress=on_progress)

        update_job(job_id, status="done")
    except Exception as e:
        update_job(job_id, status="error", error=str(e))

@api.route('/')
def index():
    return render_template("index.html")

@api.route('/pick-path')
def pick_folder():
    mode = request.args.get('mode', 'folder')  # default to folder picker
    result = []

    if mode == 'media':
        target = Tk_dialog_mediapath
    else:
        target = Tk_dialog_filepath

    thread = threading.Thread(target=target, args=(result,))
    thread.start()
    thread.join()

    return jsonify({"path": result[0] if result else None})

@api.route('/sort-media', methods=['POST'])
def sort_media():
    data = request.get_json()
    job_id = create_job()

    thread = threading.Thread(
        target=run_sort_job,
        args=(job_id, data["source"], data["destination"], data["move"]),
        daemon=True,
    )
    thread.start()

    return jsonify({"job_id": job_id})

@api.route('/find-media', methods=['POST'])
def find_media():
    data = request.get_json()
    job_id = create_job()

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

if __name__ == '__main__':
    api.run(debug=True, use_reloader=False)
