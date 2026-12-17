# Media Sorter

Automatically organizes photo and video libraries by the people in them. Rather than manually sorting through thousands of files, Media Sorter detects faces, groups them by identity using clustering, and arranges your media into folders - no labels or training data required.

## How It Works

1. **Detection** - DeepFace scans your media library and extracts face embeddings using a RetinaFace detector and ArcFace model
2. **Clustering** - DBSCAN groups embeddings into identities, followed by an agglomerative merge pass to recover faces that were initially marked as noise but belong to an existing person
3. **Sorting** - Media is copied or moved into per-identity folders based on the clustering result
4. **Search** - A query image can be used to find all media containing a specific person

## Features

- Supports photos and videos
- Runs fully locally - no external APIs or cloud uploads
- Flask API with a built-in HTML/JS frontend for browsing, sorting, and searching (to be finished)
- Face search: provide a query image to find matching media across your library

## Requirements

- Python 3.9+
  
## Installation

```bash
git clone https://github.com/Kaybo-hub/MediaSorter.git
cd MediaSorter
pip install -r requirements.txt
```

## Usage

**Start the app:**
```bash
python api.py
```

Then open `http://localhost:5000` in your browser.

**Sort a folder:**
Point the UI at a folder of media and hit Sort. Clustered results will be organized into subfolders by detected identity.

**Search by face:**
Upload a query image in the Search tab to find all media in your library containing that person.

## Project Status

Active development. Planned additions include object-based filtering via YOLOv10 and natural language media queries.
