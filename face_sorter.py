from deepface import DeepFace
from pathlib import Path
import shutil
from sklearn.cluster import DBSCAN
import numpy as np
from collections import defaultdict
from sklearn.preprocessing import normalize
from scipy.spatial.distance import cosine
import sys

img_ext = ('.png', '.jpg', '.jpeg', '.jpe', '.webp', '.tiff', '.bmp', '.dib', '.hdr', '.pic', '.jfif')

def get_face_data(filepath):
    imgs = [str(f) for f in Path(filepath).iterdir() if str(f).lower().endswith(img_ext)]
    if imgs == []:
        print("No valid images found.")
        sys.exit(1)
        
    
    face_data = []
    for img_path in imgs:
        results = DeepFace.represent(
            img_path,
            model_name="ArcFace",
            detector_backend="retinaface",
            enforce_detection=False
        )

        for i, face in enumerate(results):
            face_data.append({
                "img": img_path,
                "embedding": face["embedding"],
                "face_id": i,
                "face_confidence": face["face_confidence"]
            })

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

    # Save clean clusters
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

# Save unknowns
def save_unknown_faces(unknown_faces, destination):
    unknown_path = destination + "\\unknown"
    Path(unknown_path).mkdir(exist_ok=True)

    added_images = set()

    for face in unknown_faces:
        img_path = face["img"]

        if img_path not in added_images:
            shutil.copy2(img_path, unknown_path)
            added_images.add(img_path)

# Save no faces
def save_no_faces(no_faces, destination):
    no_face_path = destination +"\\no_face"
    Path(no_face_path).mkdir(exist_ok=True)

    added_imgs = set()

    for img_path in no_faces:

        if img_path not in added_imgs:
            shutil.copy2(img_path, no_face_path)
            added_imgs.add(img_path)

def main():
    print("Enter the filepath for the media:")
    source = input()
    print("Enter the filepath for the output:")
    destination = input()

    valid_faces, embeddings, no_faces = get_face_data(source)

    labels = get_clusters(embeddings)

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