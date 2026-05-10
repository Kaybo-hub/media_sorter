from deepface import DeepFace
from pathlib import Path
import shutil
from sklearn.cluster import DBSCAN
from sklearn.cluster import AgglomerativeClustering
import numpy as np
from collections import defaultdict
from sklearn.preprocessing import normalize
from scipy.spatial.distance import cosine
import sys
import cv2
import tempfile

img_ext = ('.png', '.jpg', '.jpeg', '.jpe', '.webp', '.tiff', '.bmp', '.dib', '.hdr', '.pic', '.jfif')
vid_ext = ('.mp4', '.mov', '.avi', '.mkv', '.webm', '.flv', '.wmv', '.asf')

def get_face_data(filepath, tmp_dir):
    media = [str(f) for f in Path(filepath).iterdir() if str(f).lower().endswith(img_ext) or str(f).lower().endswith(vid_ext)]
    if media == []:
        print("No valid images found.")
        sys.exit(1)
        
    face_data = []

    for media_path in media:
        if media_path.lower().endswith(img_ext):
            results = get_enumeration(media_path)
        
        # If it's a video, get first or 1/3 frame of video's embedding
        elif media_path.lower().endswith(vid_ext):
            frame_path = extract_frame(media_path, tmp_dir)
            if frame_path == None:
                face_data.append({
                    "media": media_path,
                    "embedding": None,
                    "face_id": 0,
                    "face_confidence": 0.0
                })
            else:
                results = get_enumeration(frame_path)
        try:
            for i, face in enumerate(results):
                face_data.append({
                    "img": media_path,
                    "embedding": face["embedding"],
                    "face_id": i,
                    "face_confidence": face["face_confidence"]
                })
        except:
            print("No result, skipping...")

    valid_faces = [f for f in face_data if f["face_confidence"] != 0.0]
    embeddings = np.array([f["embedding"] for f in valid_faces])
    embeddings = normalize(embeddings)

    no_faces = [f["img"] for f in face_data if f["face_confidence"] == 0]
    return (valid_faces, embeddings, no_faces)

def get_clusters(embeddings):
    labels = DBSCAN(
        metric="cosine",
        eps=0.65,
        min_samples=2
    ).fit_predict(embeddings)
    return labels

def get_aclusters(embeddings):
    labels = AgglomerativeClustering(
        distance_threshold=0.65,
        linkage='average',
        metric="cosine",
        n_clusters=None
    ).fit_predict(embeddings)
    return labels

def split_cluster(faces, threshold):
    subclusters = []

    for face in faces:
        placed = False

        for sub in subclusters:
            # compute centroid of subcluster
            centroid = np.mean([f["embedding"] for f in sub], axis=0)

            if cosine(face["embedding"], centroid) < threshold:
                sub.append(face)
                placed = True
                break

        if not placed:
            subclusters.append([face])

    return subclusters

def sort_clusters(valid_faces, labels):
    clusters = defaultdict(list)

    for f, label in zip(valid_faces, labels):
        clusters[label].append(f)

    final_clusters = []
    unknown_faces = []

    for label, faces in clusters.items():
        if label == -1:
            unknown_faces.extend(faces)
            continue

        # split each DBSCAN cluster into clean subclusters
        split = split_cluster(faces, threshold=0.65)
        final_clusters.extend(split)
    return final_clusters, unknown_faces

def save_known_faces(final_clusters, destination):
    folder_index = 0

    # save clean clusters
    for faces in final_clusters:
        filepath = destination + f"\\person_{folder_index}"
        Path(filepath).mkdir(exist_ok=True)

        added_images = set()

        for face in faces:
            img_path = face["img"]

            if img_path not in added_images:
                shutil.copy2(img_path, filepath)
                added_images.add(img_path)

        folder_index += 1

# save unknowns
def save_unknown_faces(unknown_faces, destination):
    unknown_path = destination + "\\unknown"
    Path(unknown_path).mkdir(exist_ok=True)

    added_images = set()

    for face in unknown_faces:
        img_path = face["img"]

        if img_path not in added_images:
            shutil.copy2(img_path, unknown_path)
            added_images.add(img_path)

# save no faces
def save_no_faces(no_faces, destination):
    no_face_path = destination +"\\no_face"
    Path(no_face_path).mkdir(exist_ok=True)

    added_imgs = set()

    for img_path in no_faces:

        if img_path not in added_imgs:
            shutil.copy2(img_path, no_face_path)
            added_imgs.add(img_path)

def extract_frame(filepath, tmp_dir):
    video = cv2.VideoCapture(filepath)

    if video.isOpened():
        print("video is opened")
        total_frames = int(video.get(cv2.CAP_PROP_FRAME_COUNT))
        flag, frame = video.read()
        if total_frames >= 0 and flag:   
                tmp_img_path = tmp_dir+"\\frame.jpg"
                cv2.imwrite(tmp_img_path, frame)
                if face_verification(tmp_img_path):
                    print("face found")
                    return tmp_img_path
                # if the first frame doesn't have a face, just send the frame 1/3 through the video        
                else:
                    fc = total_frames // 3
                    video.set(cv2.CAP_PROP_POS_FRAMES, fc)
                    flag, frame = video.read()
                    cv2.imwrite(tmp_img_path, frame)
                    return tmp_img_path
    return None

def face_verification(filepath):
    try:
        face_data = DeepFace.extract_faces(filepath, enforce_detection=False, detector_backend='retinaface')
    except:
        print("Invalid image path")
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
    except:
        print("Invalid image path: "+filepath)
        return None
    
    return results

def main():
    with tempfile.TemporaryDirectory() as tmp_dir:
        print("Enter the filepath for the media:")
        source = input()
        print("Enter the filepath for the output:")
        destination = input()

        valid_faces, embeddings, no_faces = get_face_data(source, tmp_dir)

        labels = get_aclusters(embeddings)

        final_faces, unknown_faces = sort_clusters(valid_faces, labels)

        save_known_faces(final_faces, destination)
        save_unknown_faces(unknown_faces, destination)
        save_no_faces(no_faces, destination)

if __name__ == "__main__":
    main()

# img1 = "H:\\v6.jpg"
# img2 = "H:\\v7.jpg"
# x = DeepFace.represent(img2)
# result = DeepFace.verify(img1, img2, model_name="ArcFace", detector_backend="retinaface")
# print(x)

# print(result)
# for file in Path(source).iterdir():
#    if file.is_file():
#        shutil.copy2(file, destination)