import hashlib
import threading
from pathlib import Path

import torch
from PIL import Image
from transformers import AutoModel, AutoProcessor

MODEL_ID = "google/siglip-base-patch16-224"
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".jpe", ".webp", ".tiff", ".bmp", ".dib", ".jfif"}
CACHE_DIR = Path("embed_cache")

DEFAULT_QUERY_TEMPLATES = [
    "{q}",
    "a photo of {q}",
    "a clear photo of {q}",
    "a candid photo of {q}",
    "{q} in natural lighting",
]

_device = "cuda" if torch.cuda.is_available() else "cpu"
_model = None
_processor = None
_lock = threading.RLock()      # one thread on the model at a time
_indexes = {}                  # folder -> {"paths": [Path], "feats": tensor}


def _load_model():
    global _model, _processor
    with _lock:
        if _model is None:
            _model = AutoModel.from_pretrained(MODEL_ID).to(_device).eval()
            _processor = AutoProcessor.from_pretrained(MODEL_ID)


def _pooled(out):
    return out.pooler_output if hasattr(out, "pooler_output") else out

def _expand_query(query, templates=DEFAULT_QUERY_TEMPLATES):
    cleaned = " ".join(query.strip().split())
    if not cleaned:
        return []
    expanded = []
    for tpl in templates:
        phrase = tpl.format(q=cleaned).strip()
        if phrase and phrase not in expanded:
            expanded.append(phrase)
    return expanded

def _encode_expanded_query(query, templates=DEFAULT_QUERY_TEMPLATES, use_ensemble=True):
    prompts = _expand_query(query, templates) if use_ensemble else [query.strip()]
    if not prompts:
        raise ValueError("query_must_not_be_empty")

    _load_model()
    with _lock, torch.no_grad():
        inputs = _processor(
            text=prompts,
            padding="max_length",
            truncation=True,
            return_tensors="pt",
        ).to(_device)
        t = _pooled(_model.get_text_features(**inputs))
        t = torch.nn.functional.normalize(t, dim=-1).cpu()

        # Average across prompt variations and re-normalize to unit length
        t_mean = t.mean(dim=0, keepdim=True)
        t_mean = torch.nn.functional.normalize(t_mean, dim=-1)
    return t_mean

def index_folder(folder, on_progress=None, should_cancel=None, batch_size=32):
    folder = str(Path(folder).resolve())
    all_paths = sorted(p for p in Path(folder).rglob("*") if p.suffix.lower() in IMAGE_EXTS)

    # Reuse the on-disk cache if the file list hasn't changed
    CACHE_DIR.mkdir(exist_ok=True)
    cache_file = CACHE_DIR / (hashlib.md5(folder.encode()).hexdigest() + ".pt")
    if cache_file.exists():
        saved = torch.load(cache_file)
        if saved["paths"] == [str(p) for p in all_paths]:
            _indexes[folder] = {"paths": all_paths, "feats": saved["feats"]}
            return

    _load_model()
    feats, ok_paths = [], []
    total = len(all_paths)

    for i in range(0, total, batch_size):
        if should_cancel and should_cancel():
            return
        imgs, batch_ok = [], []
        for p in all_paths[i:i + batch_size]:
            try:
                imgs.append(Image.open(p).convert("RGB"))
                batch_ok.append(p)
            except Exception:
                continue                     # skip unreadable files
        if imgs:
            with _lock, torch.no_grad():
                inputs = _processor(images=imgs, return_tensors="pt").to(_device)
                f = _pooled(_model.get_image_features(**inputs))
                feats.append(torch.nn.functional.normalize(f, dim=-1).cpu())
            ok_paths.extend(batch_ok)
        if on_progress:
            on_progress(min(i + batch_size, total), total, batch_ok[-1].name if batch_ok else "")

    feats = torch.cat(feats) if feats else torch.empty(0, 768)
    torch.save({"paths": [str(p) for p in ok_paths], "feats": feats}, cache_file)
    _indexes[folder] = {"paths": ok_paths, "feats": feats}


def search(
    folder,
    query,
    top_n=50,
    threshold=None,
    templates=DEFAULT_QUERY_TEMPLATES,
    use_ensemble=True,
):
    folder = str(Path(folder).resolve())
    index = _indexes.get(folder)
    if index is None:
        raise KeyError("folder_not_indexed")

    t = _encode_expanded_query(query, templates=templates, use_ensemble=use_ensemble)
    scores = (index["feats"] @ t.T).squeeze(1)
    ranked = scores.argsort(descending=True)[:top_n]

    results = []
    for i in ranked:
        s = float(scores[i])
        if threshold is not None and s < threshold:
            break
        p = index["paths"][int(i)]
        results.append({
            "name": p.name,
            "rel": p.relative_to(folder).as_posix(),
            "score": s,
        })
    return results