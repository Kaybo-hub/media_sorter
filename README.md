# Media Sorter

Organizes and searches photo and video libraries on your own machine. It does two things: it sorts media into folders by the people in it, and it finds photos and video moments from a plain-language description. Nothing is uploaded anywhere; after the one-time model downloads, everything runs locally.

## Features

- **Sort by faces:** detects faces, groups them by identity, and copies or moves media into one folder per person. No labels or training data needed.
- **Find a person:** give it a reference photo and it collects the photos and videos whose main face matches that person.
- **Search by prompt:** describe what you want ("a photo of a dog", "a man in a gorilla suit") and search photos, one video, or every video in a folder. Video results are clips with a start and end time, not just a list of files.
- Photos and videos are both supported.
- A Flask API with a React frontend. Jobs run in the background with progress and a Cancel button.

## How it works

### Face sorting and person search

1. **Detection:** DeepFace scans each file and extracts a face embedding using a RetinaFace detector and an ArcFace model. Only the main face in each photo is used (the first one detected, if it passes a 0.85 confidence check). A video is represented by a single frame: the first frame, or the frame a third of the way in if the first has no face.
2. **Clustering:** DBSCAN groups the embeddings by cosine distance into identities. Each group is then re-checked with a tighter threshold to split people who were wrongly merged, and leftover single faces are added to the nearest existing person when they are close enough to that person's average face. Anything that still doesn't fit goes to `unknown`.
3. **Sorting:** media is copied or moved into `person_0`, `person_1`, ... folders. Faces that didn't fit any person go to `unknown`, and files with no detectable face go to `no_face`.
4. **Find a person:** the reference photo is embedded the same way, and every file whose main face is within the match threshold goes to `person_0`. Everything else goes to `unknown` or `no_face`.

Face processing runs on the CPU. It reads only the files directly inside the input folder, not subfolders.

### Prompt search

Prompt search uses [SigLIP](https://huggingface.co/google/siglip-base-patch16-224) through Hugging Face `transformers`. It is an image-text model: a picture and a sentence are turned into vectors in the same space and compared, and a higher score means a closer match. It only ever sees single still frames, so it has no sense of motion or sound. If the GPU is available through PyTorch, SigLIP uses it.

- **Queries** are expanded into a few phrasings ("a photo of ...", "a clear photo of ...") and averaged, which scores more reliably than a bare word.
- **Photos:** a folder is indexed once, and the result is cached. After that, a search is a quick comparison against the cached embeddings.
- **Videos** are searched in stages:
  1. *Scan:* one frame per second is embedded and scored against the query. The embeddings are cached, so searching the same video again with a new query is quick.
  2. *Find matches:* starting from the highest-scoring frame, the match grows outward while the score stays high. Short dips are tolerated. The result is the full stretch from where the subject appears to where it leaves, not a fixed window around a peak.
  3. *Merge:* matches separated by a short break, or by a longer break whose scores still look like a match, become one clip, so a subject leaving the frame for a moment doesn't split a clip in two.
  4. *Refine:* only the start and end of each clip are re-checked at four frames per second, so the edges are accurate to a fraction of a second. Very short clips are widened to at least 5 seconds so they are watchable.


### Search options

| Option | What it does |
|---|---|
| Results to show | Maximum number of results (clips for videos). |
| Minimum score | Hides results scoring below it. Scores are similarities, not probabilities, and the level of "no match" differs per video, so tune it against a few results. Clear the box to see everything. |
| Videos | Don't search videos, search one video, or search every video in the folder (slower). Photos and videos can be searched together. |
| Sort clips by | Score (best first), or time in the video. Re-sorting never runs a new search. |
| Ignore title cards and on-screen text | Skips frames that are mostly text, so searching for "gorilla" doesn't return a title card with that word on it. Turn it off when you are searching for text itself. |

## Requirements

- **Python 3.12 or newer**
- **Node.js 20.19 or newer** (for the frontend)
- An NVIDIA GPU is optional. Only prompt search benefits from it, through the CUDA build of PyTorch. You do not need to install the CUDA Toolkit, because the PyTorch wheel includes the CUDA libraries; you only need a current NVIDIA driver.
- On Linux, the file pickers need Tk: `sudo apt install python3-tk`

## Installation

1. Clone the repository:

   ```bash
   git clone https://github.com/Kaybo-hub/MediaSorter.git
   cd MediaSorter
   ```

2. Create and activate a virtual environment:

   ```bash
   python -m venv .venv
   .venv\Scripts\activate          # Linux/macOS: source .venv/bin/activate
   ```

3. Install PyTorch first. It is not in `requirements.txt` because the GPU build comes from PyTorch's own index.

   ```bash
   # NVIDIA GPU (copy the current command from pytorch.org if cu134 has moved on):
   pip install torch==2.15.0 --index-url https://download.pytorch.org/whl/cu134

   # No NVIDIA GPU:
   pip install torch==2.15.0
   ```

4. Install everything else:

   ```bash
   pip install -r requirements.txt
   ```

5. Keep a single OpenCV. Several dependencies each pull in their own OpenCV package, and they overwrite each other:

   ```bash
   pip uninstall -y opencv-python opencv-python-headless opencv-contrib-python-headless
   pip install opencv-python==4.13.0.92
   ```

6. Check that PyTorch sees your GPU (optional):

   ```bash
   python -c "import torch; print(torch.cuda.is_available())"
   ```

7. Install the frontend:

   ```bash
   cd frontend
   npm install
   ```

The first run downloads the SigLIP model from Hugging Face, so it needs an internet connection once. The face models are also downloaded automatically the first time they are used. After that, everything works offline.

## Usage

### Development

Run the backend and the frontend in two terminals:

```bash
python api.py                  # terminal 1: Flask on http://127.0.0.1:5000
cd frontend && npm run dev     # terminal 2: open the address Vite prints (usually http://localhost:5173)
```

The Vite dev server forwards API calls to Flask. If you add a Flask route, add its prefix to `API_ROUTES` in `frontend/vite.config.js`, or the browser will receive the web page instead of the response.

### Production

```bash
cd frontend && npm run build
python api.py
```

Flask serves the built app from `frontend/dist`, so open `http://localhost:5000`.

### Using the app

The file and folder pickers are native dialogs opened by the server, so the server must run on the same machine as your browser. The server runs one job at a time; while one is running the other tabs are locked, and the running job can be cancelled.

**Sort by faces:** choose an input folder and an output folder, then Sort. Results appear as one section per folder created: each `person_N`, plus `unknown` and `no_face`. Tick "Move files instead of copying" to move instead of copy.

**Find a person:** choose a reference photo, an input folder and an output folder, then Find person. The photo needs one clearly detectable face. Matches go to `person_0`.

**Search by prompt:** choose a folder (or a single video), type a description, and Search. The first search of a photo folder indexes it, which can take a while; later searches are quick. The first scan of a long video also takes a while, mostly because decoding the video dominates, and is cached afterwards. Click a thumbnail to view it. For a video clip, the player starts at the clip's start and stops at its end. Subfolders are included.

## Configuration

Video search settings are constants at the top of `semantic_search.py`.

| Setting | Default | Meaning |
|---|---|---|
| `COARSE_STEP` | 1.0 s | Spacing of the first scan. |
| `FINE_STEP` | 0.25 s | Spacing when refining clip edges. |
| `MATCHES_PER_VIDEO` | `None` | Per-video limit. `None` means "Results to show" is the only limit. |
| `MATCH_FRACTION` | 0.3 | A match lasts while the score stays above the background by this share of the peak's height. Lower gives longer clips. |
| `MAX_GAP_SAMPLES` | 2 | A dip of this many samples doesn't end a match. |
| `MIN_PEAK_SHARE` | 0.8 | After the best match, another must reach this share of the best peak's height. Higher gives fewer, stronger matches. |
| `MERGE_BRIDGE_SECONDS` | 10 | A break this short between two matches is bridged. |
| `MERGE_MAX_SECONDS` | 70 | A longer break, up to this, is bridged only if the scores across it still look like a match. |
| `MERGE_DIP_SHARE` | 0.5 | How demanding that test is (lower merges more). |
| `MIN_CLIP_SECONDS` | 5.0 | Clips shorter than this are widened. `0` turns it off. |
| `TEXT_CARD_MARGIN` | 0.0 | Raise it if real scenes get skipped as title cards, lower it if cards slip through. |

Face sorting has two constants at the top of `face_sorter.py`:

| Setting | Default | Meaning |
|---|---|---|
| `CLUSTER_THRESHOLD` | 0.65 | Cosine distance within which two faces count as the same person. Lower is stricter (more, smaller groups), higher merges more. Also the match threshold for Find a person. |
| `CONFIDENCE_THRESHOLD` | 0.85 | Minimum detector confidence for a face to be used. |

## Tuning and debugging

Two helpers print what the search is seeing. Run them from the project folder:

```bash
# Score of every sampled frame, and how text-like each frame is
python -c "import semantic_search as s; s.debug_scores(r'C:\path\video.mp4', 'a banana')"

# The matches found before merging, and why each neighbouring pair did or didn't merge
python -c "import semantic_search as s; s.debug_matches(r'C:\path\video.mp4', 'a banana')"

```

Both need the video to have been scanned once already (they use the cache).

## Cache

Embeddings and thumbnails are stored in `embed_cache/`, relative to the folder you start the server from. Starting the server from a different folder creates a second cache and re-scans everything. The folder is safe to delete; the only cost is re-scanning. Add `embed_cache/`, `.venv/`, `frontend/node_modules/` and `frontend/dist/` to `.gitignore`.

## Project layout

```
api.py                 Flask API, background jobs, file pickers, media and thumbnail routes
face_sorter.py         face detection, clustering, sorting, person search
semantic_search.py     SigLIP prompt search for photos and video, thumbnails, debug helpers
requirements.txt       Python dependencies (PyTorch is installed separately)
frontend/
  vite.config.js       dev server and API proxy
  src/
    App.jsx            tabs, and the one-job-at-a-time lock
    api.js             fetch helpers
    hooks/             useJob (start, poll, cancel), useSortJob, useMediaSearch
    components/        one component per file: Tabs, Panel, PathPicker, JobProgress,
                       Gallery, Tile, MediaModal, SortPanel, FindPanel, SearchPanel, ...
    utils/             format.js, results.js
embed_cache/           generated: embeddings and thumbnails
```

### API

| Route | Purpose |
|---|---|
| `POST /sort-media`, `POST /find-media` | Start a face-sorting or find-person job |
| `POST /index-folder` | Index a photo folder for prompt search (job) |
| `POST /search` | Search an indexed photo folder (returns `409 folder_not_indexed` if it needs indexing) |
| `POST /search-videos` | Search one or more videos (job; returns clips) |
| `GET /job-status/<id>`, `POST /cancel-job/<id>` | Poll or cancel a job |
| `GET /gallery` | Output folders of the latest sort or find job |
| `GET /pick-path` | Open a native file or folder dialog |
| `/outputs/...`, `/search-files/...`, `/media/<token>` | Serve images and videos |
| `/outputs-thumb/...`, `/clip-thumb/<token>` | Video thumbnails |

## Limitations

- SigLIP scores whole frames, so a small object in a busy scene scores weakly, and text visible on screen can match a query. Judge scores relative to other results rather than as absolute values.
- Browsers play mp4 and webm, and usually mov. Other video formats still get a thumbnail and a time range, but may not play in the viewer.
- Video timestamps are computed from frame number and frame rate, so a variable frame rate file can drift over a long video.
- Face sorting uses one face per file (the main one), so in a group photo it can't tell whether the person you want is also there. A video is judged from a single frame.
- Face sorting runs on the CPU, so very large libraries take a while.
- Cancel works while faces are being scanned, before any file is copied or moved. Once copying starts, the job runs to the end.
- One job runs at a time.