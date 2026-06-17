import os
import sys

from deepface import DeepFace
from pathlib import Path
import shutil
import numpy as np
from sklearn.cluster import ( DBSCAN, AgglomerativeClustering )
from sklearn.preprocessing import normalize
from collections import defaultdict
from scipy.spatial.distance import cosine
import cv2
import tempfile

os.environ['TF_CPP_MIN_LOG_LEVEL'] = '2'      # suppresses INFO and WARNING logs
os.environ['TF_ENABLE_ONEDNN_OPTS'] = '0'      # suppresses the oneDNN message specifically
os.environ['ABSL_MIN_LOG_LEVEL'] = '3'         # suppresses the absl messages

IMG_EXT = {'.png', '.jpg', '.jpeg', '.jpe', '.webp', '.tiff', '.bmp', '.dib', '.hdr', '.pic', '.jfif'}
VID_EXT = {'.mp4', '.mov', '.avi', '.mkv', '.webm', '.flv', '.wmv', '.asf'}
CLUSTER_THRESHOLD = 0.65
CONFIDENCE_THRESHHOLD = 0.85

def get_face_data(filepath, tmp_dir):
    media = [f for f in Path(filepath).iterdir() if f.suffix.lower() in IMG_EXT or f.suffix.lower() in VID_EXT]
    if not media:
        print("No valid images found.")
        sys.exit(1)
        
    face_data = []

    for media_path in media:
        if media_path.suffix.lower() in IMG_EXT:
            results = get_enumeration(media_path)

            if results is None:
                continue
        
        # If it's a video, get first or 1/3 frame of video's embedding
        elif media_path.suffix.lower() in VID_EXT:
            frame_path = extract_frame(media_path, tmp_dir)
            if frame_path is None:
                face_data.append({
                    "media": media_path,
                    "embedding": None,
                    "face_id": 0,
                    "face_confidence": 0.0
                })
            else:
                results = get_enumeration(frame_path)

                if results is None:
                    continue

        for i, face in enumerate(results):
            face_data.append({
                "media": media_path,
                "embedding": face["embedding"],
                "face_id": i,
                "face_confidence": face["face_confidence"]
            })


    valid_faces = [f for f in face_data if f["face_confidence"] >= CONFIDENCE_THRESHHOLD and f["face_id"] == 0]

    if not valid_faces:
        print("No faces detected in any media.")
        sys.exit(1)
    
    embeddings = np.array([f["embedding"] for f in valid_faces])
    embeddings = normalize(embeddings)

    no_faces = [f["media"] for f in face_data if f["face_confidence"] == 0]
    return valid_faces, embeddings, no_faces

def get_clusters(embeddings):
    labels = DBSCAN(
        metric="cosine",
        eps=CLUSTER_THRESHOLD,
        min_samples=2
    ).fit_predict(embeddings)
    return labels

def get_aclusters(embeddings):
    labels = AgglomerativeClustering(
        distance_threshold=CLUSTER_THRESHOLD,
        linkage='single',
        metric="cosine",
        n_clusters=None    ).fit_predict(embeddings)
    return labels

def split_cluster(faces, threshold):
    if len(faces) <= 1:
        return [faces]
    
    embeddings = np.array([f["embedding"] for f in faces])
    # Re-run DBSCAN on this cluster with a tighter threshhold
    labels = DBSCAN(metric="cosine", eps=threshold * 0.85, min_samples=1).fit_predict(embeddings)

    subclusters = defaultdict(list)
    for face, label in zip(faces, labels):
        subclusters[label].append(face)
    return list(subclusters.values())

def sort_clusters(valid_faces, labels):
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
                final_clusters.append(subcluster)  # was final_clusters.extend(split) — also a bug

    # rescue runs once after all clusters are built
    if final_clusters:
        final_clusters, remaining_singles = rescue_singles(singles, final_clusters, threshold=CLUSTER_THRESHOLD)
    else:
        remaining_singles = singles

    unknown_faces.extend(remaining_singles)

    return final_clusters, unknown_faces

def save_known_faces(known_faces, unknown_faces, no_faces, destination):
    for i, faces in enumerate(known_faces):
        cluster_path = Path(destination) / f"person_{i}"

        media_paths = [face["media"] for face in faces]

        copy_unique_images(media_paths, cluster_path)

    copy_unique_images([face["media"] for face in unknown_faces], Path(destination) / "unknown")
    copy_unique_images(no_faces, Path(destination) / "no_face")

def copy_unique_images(media_paths, destination):
    destination.mkdir(parents=True, exist_ok=True)
    copied = set()

    for media_path in media_paths:
        if media_path not in copied:
            shutil.copy2(media_path, destination)
            copied.add(media_path)

def extract_frame(filepath, tmp_dir):
    video = cv2.VideoCapture(filepath)

    if video.isOpened():
        total_frames = int(video.get(cv2.CAP_PROP_FRAME_COUNT))
        flag, frame = video.read()
        if total_frames >= 0 and flag:   
                tmp_img_path = Path(tmp_dir) / "frame.jpg"
                cv2.imwrite(str(tmp_img_path), frame)
                if face_verification(tmp_img_path):
                    return tmp_img_path
                # if the first frame doesn't have a face, just send the 1/3 frame      
                else:
                    fc = total_frames // 3
                    video.set(cv2.CAP_PROP_POS_FRAMES, fc)
                    flag, frame = video.read()
                    cv2.imwrite(str(tmp_img_path), frame)
                    return tmp_img_path
    return None

def face_verification(filepath):
    try:
        face_data = DeepFace.extract_faces(filepath, enforce_detection=False, detector_backend='retinaface')
    except Exception as e:
        print(f"Invalid image path: {e}")
        return False
    
    for face in face_data:
        if face["confidence"] > 0:
            return True
    
    return False

def get_enumeration(filepath):
    try:
        results = DeepFace.represent(
            filepath,
            model_name="ArcFace",
            detector_backend="retinaface",
            enforce_detection=False
        )
    except Exception as e:
        print(f"Invalid image path: {filepath}, {e}")
        return None
    
    return results

def rescue_singles(singles, final_clusters, threshold):
    still_unknown = []

    for face in singles:
        best_cluster_idx = None
        best_distance = float('inf')

        for i, cluster in enumerate(final_clusters):
            centroid = np.mean([f["embedding"] for f in cluster], axis=0)
            centroid = centroid / np.linalg.norm(centroid)
            dist = cosine(face["embedding"], centroid)

            if dist < best_distance:
                best_distance = dist
                best_cluster_idx = i

        # decision made AFTER the loop, once best match is found
        if best_distance < threshold and best_cluster_idx is not None:
            final_clusters[best_cluster_idx].append(face)
        else:
            still_unknown.append(face)

    return final_clusters, still_unknown


def main():
    with tempfile.TemporaryDirectory() as tmp_dir:
        print("Enter the filepath for the media:")
        source = input()
        print("Enter the filepath for the output:")
        destination = input()

        valid_faces, embeddings, no_faces = get_face_data(source, tmp_dir)

        labels = get_clusters(embeddings)

        final_faces, unknown_faces = sort_clusters(valid_faces, labels)

        save_known_faces(final_faces, unknown_faces, no_faces, destination)


if __name__ == "__main__":
    main()