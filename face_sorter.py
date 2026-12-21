"""
face_sorter.py

Clusters faces found across a folder of images/videos into per-person
groups using DeepFace (ArcFace + RetinaFace) embeddings, then copies the
sorted media into per-person output folders.
"""

import os

os.environ["TF_CPP_MIN_LOG_LEVEL"] = "3"
os.environ["TF_ENABLE_ONEDNN_OPTS"] = "0"
os.environ["ABSL_MIN_LOG_LEVEL"] = "3"

import shutil
import tempfile
from pathlib import Path
from collections import defaultdict

import cv2
import numpy as np
from deepface import DeepFace
from sklearn.cluster import DBSCAN, AgglomerativeClustering
from sklearn.preprocessing import normalize
from scipy.spatial.distance import cosine


IMG_EXT = {".png", ".jpg", ".jpeg", ".jpe", ".webp", ".tiff", ".bmp", ".dib", ".hdr", ".pic", ".jfif"}
VID_EXT = {".mp4", ".mov", ".avi", ".mkv", ".webm", ".flv", ".wmv", ".asf"}

CLUSTER_THRESHOLD = 0.65
CONFIDENCE_THRESHOLD = 0.85


def get_enumeration(filepath):
    """Run DeepFace.represent on a single image and return its face list, or None on failure."""
    try:
        results = DeepFace.represent(
            filepath,
            model_name="ArcFace",
            detector_backend="retinaface",
            enforce_detection=False,
        )
    except Exception as e:
        print(f"Invalid image path: {filepath}, {e}")
        return None

    return results

def face_verification(filepath):
    """Quick check for whether a frame contains at least one detectable face."""
    try:
        face_data = DeepFace.extract_faces(
            filepath, enforce_detection=False, detector_backend="retinaface"
        )
    except Exception as e:
        print(f"Invalid image path: {e}")
        return False

    for face in face_data:
        if face["confidence"] > 0:
            return True

    return False

def extract_frame(filepath, tmp_dir):
    """Pull a representative frame from a video - try frame 0 first, fall back to the 1/3 mark."""
    video = cv2.VideoCapture(filepath)

    if video.isOpened():
        total_frames = int(video.get(cv2.CAP_PROP_FRAME_COUNT))
        flag, frame = video.read()

        if total_frames >= 0 and flag:
            tmp_img_path = Path(tmp_dir) / "frame.jpg"
            cv2.imwrite(str(tmp_img_path), frame)

            if face_verification(tmp_img_path):
                return tmp_img_path

            # First frame had no face - fall back to the 1/3 frame instead
            fc = total_frames // 3
            video.set(cv2.CAP_PROP_POS_FRAMES, fc)
            flag, frame = video.read()
            cv2.imwrite(str(tmp_img_path), frame)
            return tmp_img_path

    return None

def collect_media_files(filepath):
    """Find every image/video in the folder. Exit if there's nothing to process."""
    media = [
        f for f in Path(filepath).iterdir()
        if f.suffix.lower() in IMG_EXT or f.suffix.lower() in VID_EXT
    ]
    if not media:
        raise ValueError("No images or videos were found in that folder.")
    return media

def extract_faces_from_media(media_path, tmp_dir):
    """Get the raw face list for one media file (image or video frame).
    """
    if media_path.suffix.lower() in IMG_EXT:
        results = get_enumeration(media_path)
        if results is None:
            return [{"embedding": None, "face_id": 0, "face_confidence": 0.0}]
        return results

    # Video: pull a representative frame first, then embed that frame
    frame_path = extract_frame(media_path, tmp_dir)
    if frame_path is None:
        return [{"embedding": None, "face_id": 0, "face_confidence": 0.0}]

    results = get_enumeration(frame_path)
    if results is None:
        return [{"embedding": None, "face_id": 0, "face_confidence": 0.0}]
    return results

def build_face_records(media, tmp_dir, on_progress=None, should_cancel=None):
    face_data = []
    total = len(media)

    for idx, media_path in enumerate(media, start=1):
        if should_cancel and should_cancel():
            return None
        
        for i, face in enumerate(extract_faces_from_media(media_path, tmp_dir)):
            face_data.append({
                "media": media_path,
                "embedding": face["embedding"],
                "face_id": i,
                "face_confidence": face["face_confidence"],
            })
        if on_progress:
            on_progress(idx, total, media_path.name)

    return face_data

def filter_valid_faces(face_data):
    """Keep only the primary, confident face per media item."""
    valid_faces = [
        f for f in face_data
        if f["face_confidence"] >= CONFIDENCE_THRESHOLD and f["face_id"] == 0
    ]

    if not valid_faces:
        raise ValueError("No faces were detected in any media.")

    return valid_faces

def get_face_data(filepath, tmp_dir, on_progress=None, should_cancel=None):
    media = collect_media_files(filepath)
    face_data = build_face_records(media, tmp_dir, on_progress=on_progress, should_cancel=should_cancel)

    if face_data is None:
        return None, None, None

    valid_faces = filter_valid_faces(face_data)
    embeddings = normalize(np.array([f["embedding"] for f in valid_faces]))
    no_faces = [f["media"] for f in face_data if f["face_confidence"] == 0]

    return valid_faces, embeddings, no_faces

def get_clusters(embeddings):
    """Initial pass - DBSCAN groups embeddings by cosine distance, label -1 means unclustered."""
    labels = DBSCAN(
        metric="cosine",
        eps=CLUSTER_THRESHOLD,
        min_samples=2,
    ).fit_predict(embeddings)

    return labels

def get_aclusters(embeddings):
    """Alternative clustering pass using agglomerative clustering instead of DBSCAN."""
    labels = AgglomerativeClustering(
        distance_threshold=CLUSTER_THRESHOLD,
        linkage="single",
        metric="cosine",
        n_clusters=None,
    ).fit_predict(embeddings)

    return labels

def split_cluster(faces, threshold):
    """Re-run DBSCAN on a single cluster with a tighter threshold to break up false merges."""
    if len(faces) <= 1:
        return [faces]

    embeddings = np.array([f["embedding"] for f in faces])
    labels = DBSCAN(metric="cosine", eps=threshold * 0.85, min_samples=1).fit_predict(embeddings)

    subclusters = defaultdict(list)
    for face, label in zip(faces, labels):
        subclusters[label].append(face)

    return list(subclusters.values())

def rescue_singles(singles, final_clusters, threshold):
    """Try to merge singleton faces into an existing cluster by nearest centroid distance."""
    still_unknown = []

    for face in singles:
        best_cluster_idx = None
        best_distance = float("inf")

        for i, cluster in enumerate(final_clusters):
            centroid = np.mean([f["embedding"] for f in cluster], axis=0)
            centroid = centroid / np.linalg.norm(centroid)
            dist = cosine(face["embedding"], centroid)

            if dist < best_distance:
                best_distance = dist
                best_cluster_idx = i

        # Decision made after the loop, once the best match across all clusters is known
        if best_distance < threshold and best_cluster_idx is not None:
            final_clusters[best_cluster_idx].append(face)
        else:
            still_unknown.append(face)

    return final_clusters, still_unknown

def sort_clusters(valid_faces, labels):
    """Build final per-person clusters from DBSCAN labels, splitting merges and rescuing singles."""
    clusters = defaultdict(list)

    for f, label in zip(valid_faces, labels):
        clusters[label].append(f)

    final_clusters = []
    singles = []
    unknown_faces = []

    for label, faces in clusters.items():
        if label == -1:
            unknown_faces.extend(faces)
            continue

        split = split_cluster(faces, threshold=CLUSTER_THRESHOLD)
        for subcluster in split:
            if len(subcluster) < 2:
                singles.extend(subcluster)
            else:
                final_clusters.append(subcluster)

    # Rescue pass runs once, after all clusters are built
    if final_clusters:
        final_clusters, remaining_singles = rescue_singles(
            singles, final_clusters, threshold=CLUSTER_THRESHOLD
        )
    else:
        remaining_singles = singles

    unknown_faces.extend(remaining_singles)

    return final_clusters, unknown_faces

def copy_unique_images(media_paths, destination):
    """Copy each media file into destination once, skipping duplicates already copied."""
    destination.mkdir(parents=True, exist_ok=True)
    copied = set()

    for media_path in media_paths:
        if media_path not in copied:
            shutil.copy2(media_path, destination)
            copied.add(media_path)

def move_unique_images(media_paths, destination):
    """Move each media file into destination once."""
    destination.mkdir(parents=True, exist_ok=True)
    moved = set()

    for media_path in media_paths:
        if media_path not in moved:
            shutil.move(media_path, destination)
            moved.add(media_path)

def save_known_faces(known_faces, unknown_faces, no_faces, destination, move):
    """Write out person_N folders for each cluster, plus catch-all unknown/no_face folders."""
    for i, faces in enumerate(known_faces):
        cluster_path = Path(destination) / f"person_{i}"
        media_paths = [face["media"] for face in faces]
        if move:
            move_unique_images(media_paths, cluster_path)
        else:
            copy_unique_images(media_paths, cluster_path)
    if move:
        move_unique_images([face["media"] for face in unknown_faces], Path(destination) / "unknown")
        move_unique_images(no_faces, Path(destination) / "no_face")
    else:
        copy_unique_images([face["media"] for face in unknown_faces], Path(destination) / "unknown")
        copy_unique_images(no_faces, Path(destination) / "no_face")

def get_query_embedding(source_path):
    """Embed a single reference image - the face we're searching for."""
    results = get_enumeration(source_path)
    if results is None or results[0]["face_confidence"] < CONFIDENCE_THRESHOLD:
        raise ValueError(f"No confident face was found in the reference photo: {source_path}")
    return normalize(np.array([results[0]["embedding"]]))[0]


def match_against_query(query_embedding, valid_faces, embeddings, threshold):
    """Compare every face's embedding to the query and keep the ones under threshold."""
    matches = []
    non_matches = []

    for face, embedding in zip(valid_faces, embeddings):
        dist = cosine(query_embedding, embedding)
        if dist < threshold:
            matches.append(face)
        else:
            non_matches.append(face)

    return matches, non_matches

def basic_sort(source, destination, move, on_progress=None, should_cancel=None):
    with tempfile.TemporaryDirectory() as tmp_dir:
        valid_faces, embeddings, no_faces = get_face_data(source, tmp_dir, on_progress=on_progress, should_cancel=should_cancel)

        if valid_faces is None:
            return

        labels = get_clusters(embeddings)
        final_faces, unknown_faces = sort_clusters(valid_faces, labels)
        save_known_faces(final_faces, unknown_faces, no_faces, destination, move)

def find_sort(query_image, search_folder, destination, move, threshold=CLUSTER_THRESHOLD, on_progress=None, should_cancel=None):
    with tempfile.TemporaryDirectory() as tmp_dir:
        query_embedding = get_query_embedding(query_image)
        valid_faces, embeddings, no_faces = get_face_data(search_folder, tmp_dir, on_progress=on_progress, should_cancel=should_cancel)
        
        if valid_faces is None:
            return

        matches, non_matches = match_against_query(
            query_embedding, valid_faces, embeddings, threshold
        )

        cluster_path = Path(destination) / "person_0"
        media_paths = [face["media"] for face in matches]

        if move:
            move_unique_images(media_paths, cluster_path)
            move_unique_images([f["media"] for f in non_matches], Path(destination) / "unknown")
            move_unique_images(no_faces, Path(destination) / "no_face")
        else:
            copy_unique_images(media_paths, cluster_path)
            copy_unique_images([f["media"] for f in non_matches], Path(destination) / "unknown")
            copy_unique_images(no_faces, Path(destination) / "no_face")