import hashlib
import io
import threading
from pathlib import Path

import cv2
import torch
from PIL import Image
from transformers import AutoModel, AutoProcessor

MODEL_ID = "google/siglip-base-patch16-224"
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".jpe", ".webp", ".tiff", ".bmp", ".dib", ".jfif"}
VIDEO_EXTS = {".mp4", ".mov", ".avi", ".mkv", ".webm", ".flv", ".wmv", ".asf", ".m4v"}
CACHE_DIR = Path("embed_cache")

DEFAULT_QUERY_TEMPLATES = [
    "{q}",
    "a photo of {q}",
    "a clear photo of {q}",
    "a candid photo of {q}",
    "{q} in natural lighting",
]

# Video search settings
COARSE_STEP = 1.0          # pass 1: one frame every second
FINE_STEP = 0.25           # pass 2: four frames per second, only at the edges of a match
MATCHES_PER_VIDEO = None   # per-video limit; None means 'Results to show' is the only limit
MATCH_FRACTION = 0.3       # a match lasts while the score stays above the background level
                           # plus this share of the peak's height (lower = longer matches)
MAX_GAP_SAMPLES = 2        # a dip of up to this many samples doesn't end a match
MIN_PEAK_SHARE = 0.80       # a second match must reach this share of the best peak's height
MERGE_BRIDGE_SECONDS = 10.0  # a break this short between two matches is bridged (subject left frame briefly)
MERGE_MAX_SECONDS = 70.0     # a longer break (up to this) is bridged only if it still scores like a match
MERGE_DIP_SHARE = 0.5        # for those longer breaks: the average score must reach this share of
                             # MATCH_FRACTION's level (0.5 = half as demanding as a match)
MIN_CLIP_SECONDS = 5.0       # a clip shorter than this is widened around its middle (0 = off)

# 'Ignore title cards and on-screen text': a frame counts as a text card when it is closer to
# these prompts than to the scene prompts by more than TEXT_CARD_MARGIN
TEXT_CARD_PROMPTS = [
    "a slide with text on it",
    "a title card with words on a plain background",
    "a screenshot of text",
    "white text on a black background",
    "a caption in large letters",
]
SCENE_PROMPTS = [
    "a photo of people",
    "a photo of a place",
    "a photo of an animal",
    "a photo of an object",
    "a photo of food",
]
TEXT_CARD_MARGIN = 0.0     # raise if real scenes get skipped, lower if cards slip through

_device = "cuda" if torch.cuda.is_available() else "cpu"
_model = None
_processor = None
_lock = threading.RLock()      # one thread on the model at a time
_indexes = {}                  # folder -> {"paths": [Path], "feats": tensor}
_text_prompt_feats = None      # embeddings of TEXT_CARD_PROMPTS + SCENE_PROMPTS, built once
_thumb_gate = threading.Semaphore(2)   # at most two thumbnails are decoded at a time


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

def _text_card_margins(feats):
    """For each frame embedding: how much closer it is to 'a slide with text' than to
    'a photo of a scene'. Positive means it looks like a text card. Works on the cached
    embeddings, so it needs no re-scan."""
    global _text_prompt_feats
    _load_model()
    with _lock, torch.no_grad():
        if _text_prompt_feats is None:
            inputs = _processor(
                text=TEXT_CARD_PROMPTS + SCENE_PROMPTS,
                padding="max_length",
                truncation=True,
                return_tensors="pt",
            ).to(_device)
            f = _pooled(_model.get_text_features(**inputs))
            _text_prompt_feats = torch.nn.functional.normalize(f, dim=-1).cpu()
    sims = feats @ _text_prompt_feats.T                       # (frames, prompts)
    k = len(TEXT_CARD_PROMPTS)
    margin = sims[:, :k].max(dim=1).values - sims[:, k:].max(dim=1).values
    return margin.tolist()


def _text_card_flags(feats):
    return [m > TEXT_CARD_MARGIN for m in _text_card_margins(feats)]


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
    ignore_text=False,
):
    folder = str(Path(folder).resolve())
    index = _indexes.get(folder)
    if index is None:
        raise KeyError("folder_not_indexed")

    t = _encode_expanded_query(query, templates=templates, use_ensemble=use_ensemble)
    scores = (index["feats"] @ t.T).squeeze(1)
    flags = _text_card_flags(index["feats"]) if ignore_text else None
    ranked = scores.argsort(descending=True).tolist()

    results = []
    for i in ranked:
        if flags is not None and flags[i]:
            continue                              # title card or screenshot of text
        s = float(scores[i])
        if threshold is not None and s < threshold:
            break
        p = index["paths"][i]
        results.append({
            "name": p.name,
            "rel": p.relative_to(folder).as_posix(),
            "score": s,
        })
        if len(results) == top_n:
            break
    return results

def list_videos(folder):
    return sorted(p for p in Path(folder).rglob("*") if p.suffix.lower() in VIDEO_EXTS)


def _video_info(path):
    """Return (fps, duration_sec or None), or None if OpenCV can't open the file."""
    cap = cv2.VideoCapture(str(path))
    try:
        if not cap.isOpened():
            return None
        fps = cap.get(cv2.CAP_PROP_FPS)
        if not fps > 0:                      # also catches NaN
            fps = 30.0
        frames = cap.get(cv2.CAP_PROP_FRAME_COUNT)
        duration = frames / fps if frames and frames > 0 else None
        return fps, duration
    finally:
        cap.release()


def _iter_frames(path, step_sec, start_sec=0.0, end_sec=None, max_side=448):
    """Yield (timestamp_sec, PIL image) every step_sec between start_sec and end_sec."""
    cap = cv2.VideoCapture(str(path))
    try:
        if not cap.isOpened():
            return
        fps = cap.get(cv2.CAP_PROP_FPS)
        if not fps > 0:
            fps = 30.0
        step = max(1, round(fps * step_sec))

        if start_sec > 0:
            cap.set(cv2.CAP_PROP_POS_FRAMES, int(start_sec * fps))
        idx = int(cap.get(cv2.CAP_PROP_POS_FRAMES))      # where OpenCV really landed
        end_idx = None if end_sec is None else int(end_sec * fps)
        next_idx = idx

        while True:
            if end_idx is not None and idx > end_idx:
                break
            if not cap.grab():                            # decode without converting
                break
            if idx >= next_idx:
                ok, frame = cap.retrieve()
                if ok:
                    h, w = frame.shape[:2]
                    scale = max_side / max(h, w)
                    if scale < 1:                         # shrink big frames early
                        frame = cv2.resize(
                            frame,
                            (max(1, int(w * scale)), max(1, int(h * scale))),
                            interpolation=cv2.INTER_AREA,
                        )
                    yield idx / fps, Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
                next_idx += step
            idx += 1
    finally:
        cap.release()


def thumbnail(path, t, max_side=320):
    """JPEG bytes of the frame at `t` seconds (the first frame if there is none there),
    or None if the video can't be read. Cached on disk, so each frame is decoded once.
    """
    path = Path(path)
    try:
        st = path.stat()
    except OSError:
        return None
    key = f"{path.resolve()}|{st.st_size}|{st.st_mtime_ns}|{round(t, 1)}|{max_side}"
    cache_file = CACHE_DIR / "thumbs" / (hashlib.md5(key.encode()).hexdigest() + ".jpg")
    if cache_file.exists():
        return cache_file.read_bytes()

    with _thumb_gate:
        for at in (max(0.0, t), 0.0):
            frames = _iter_frames(path, 1.0, at, at + 1.0, max_side=max_side)
            try:
                first = next(frames, None)
            finally:
                frames.close()                      # releases the video file
            if first is not None:
                break
        else:
            return None

    buf = io.BytesIO()
    first[1].save(buf, "JPEG", quality=80)
    data = buf.getvalue()
    cache_file.parent.mkdir(parents=True, exist_ok=True)
    cache_file.write_bytes(data)
    return data


def _embed_pil(imgs):
    with _lock, torch.no_grad():
        inputs = _processor(images=imgs, return_tensors="pt").to(_device)
        f = _pooled(_model.get_image_features(**inputs))
        return torch.nn.functional.normalize(f, dim=-1).cpu()


def _video_cache_file(path, step):
    st = path.stat()
    key = f"{MODEL_ID}|{path}|{st.st_size}|{st.st_mtime_ns}|{step}"
    return CACHE_DIR / ("v_" + hashlib.md5(key.encode()).hexdigest() + ".pt")


def _coarse_embeddings(path, step, on_frames=None, should_cancel=None, batch_size=32):
    """Pass 1 embeddings for one video. Returns (times, feats, was_cached), or None if cancelled."""
    CACHE_DIR.mkdir(exist_ok=True)
    cache_file = _video_cache_file(path, step)
    if cache_file.exists():
        saved = torch.load(cache_file)
        return saved["times"], saved["feats"].float(), True

    _load_model()
    times, feats, batch, batch_t = [], [], [], []

    def flush():
        feats.append(_embed_pil(batch))
        times.extend(batch_t)
        batch.clear()
        batch_t.clear()
        if on_frames:
            on_frames(len(times))

    for t, img in _iter_frames(path, step):
        if should_cancel and should_cancel():
            return None
        batch.append(img)
        batch_t.append(t)
        if len(batch) == batch_size:
            flush()
    if batch:
        flush()

    if not times:
        return torch.empty(0), torch.empty(0, 0), False

    times_t = torch.tensor(times)
    feats_t = torch.cat(feats)
    torch.save({"times": times_t, "feats": feats_t.half()}, cache_file)   # half = smaller files
    return times_t, feats_t, False


def _find_matches(times, scores, top_k, min_score=None,
                  fraction=MATCH_FRACTION, max_gap=MAX_GAP_SAMPLES, skip=None):
    """Find up to top_k stretches where the score stays high around a peak.

    Start at the highest-scoring frame and walk outward in both directions while
    the score stays above a threshold (the video's background level plus `fraction`
    of the peak's height). Dips of up to `max_gap` samples don't end a match.
    Frames already inside a match are skipped when choosing the next peak, and a
    later peak must clear MIN_PEAK_SHARE of the best peak's height, so weak noise
    isn't reported as another match.

    `skip` is an optional list of booleans marking frames to ignore completely
    (title cards): they can't be peaks, can't extend a match, and don't count
    toward the background level.
    """
    n = len(scores)
    keep = [i for i in range(n) if not (skip and skip[i])]
    if not keep:
        return []
    base = sorted(scores[i] for i in keep)[len(keep) // 4]       # typical background level
    peak_floor = base + MIN_PEAK_SHARE * (max(scores[i] for i in keep) - base)
    covered = [False] * n
    matches = []

    def high(j, thr):
        return scores[j] >= thr and not (skip and skip[j])

    for i in sorted(keep, key=lambda k: scores[k], reverse=True):
        if len(matches) == top_k:
            break
        peak = scores[i]
        if min_score is not None and peak < min_score:
            break
        if matches and peak < peak_floor:             # remaining peaks are too weak
            break
        if covered[i]:
            continue

        thr = base + fraction * (peak - base)
        lo = hi = i

        j, gap = i - 1, 0                             # walk left
        while j >= 0 and not covered[j]:
            if high(j, thr):
                lo, gap = j, 0
            else:
                gap += 1
                if gap > max_gap:
                    break
            j -= 1

        j, gap = i + 1, 0                             # walk right
        while j < n and not covered[j]:
            if high(j, thr):
                hi, gap = j, 0
            else:
                gap += 1
                if gap > max_gap:
                    break
            j += 1

        for k in range(lo, hi + 1):
            covered[k] = True
        matches.append({
            "lo": lo, "hi": hi, "n": n,
            "start": times[lo], "end": times[hi],
            "peak_time": times[i], "peak_score": peak,
            "thr_start": thr, "thr_end": thr, "base": base,
        })
    return matches


def _merge_reason(cur, m, scores, skip, step, bridge_sec, max_sec, fraction, explain=False):
    """Decide whether two neighbouring matches (cur is earlier, m is later) belong together.
    Returns (join, explanation).

    The break is counted in samples (index difference), not in timestamps, so frame-rate
    rounding can't push it over a limit: at 29.97 fps a 4-sample break is 4.004 s.
      * Up to bridge_sec: join when the weaker match's peak reaches
        background + fraction * (stronger peak - background).
      * Up to max_sec: join when the scores across the break still average at least
        background + fraction * MERGE_DIP_SHARE * (weaker peak - background).
    """
    base = cur["base"]
    strong, weak = (cur, m) if cur["peak_score"] >= m["peak_score"] else (m, cur)
    gap = (m["lo"] - cur["hi"]) * step

    if gap <= bridge_sec:
        bar = base + fraction * (strong["peak_score"] - base)
        if weak["peak_score"] >= bar:
            return True, f"{gap:.0f} s break, short enough to bridge"
        return False, f"{gap:.0f} s break, but the weaker peak {weak['peak_score']:.3f} is below {bar:.3f}"

    if gap > max_sec and not explain:
        return False, f"{gap:.0f} s break is longer than {max_sec:.0f} s"

    between = [scores[j] for j in range(cur["hi"] + 1, m["lo"]) if not (skip and skip[j])]
    level = base + fraction * MERGE_DIP_SHARE * (weak["peak_score"] - base)
    avg = sum(between) / len(between) if between else None

    if gap <= max_sec:
        if avg is None:
            return False, f"{gap:.0f} s break with no usable frames"
        return avg >= level, f"{gap:.0f} s break, average score {avg:+.3f}, needs {level:+.3f}"

    note = "" if avg is None else f" (its average would be {avg:+.3f}, needing {level:+.3f})"
    return False, f"{gap:.0f} s break is longer than {max_sec:.0f} s{note}"


def _merge_matches(matches, scores, skip=None, step=COARSE_STEP, bridge_sec=MERGE_BRIDGE_SECONDS,
                   max_sec=MERGE_MAX_SECONDS, fraction=MATCH_FRACTION):
    """Combine neighbouring matches that belong to the same stretch of the video, so a
    subject that leaves the frame for a moment stays one clip (see _merge_reason).
    Raising `fraction` makes both rules stricter. `skip` frames are left out of averages."""
    merged = []
    for m in sorted(matches, key=lambda x: x["start"]):
        if merged:
            cur = merged[-1]
            join, _ = _merge_reason(cur, m, scores, skip, step, bridge_sec, max_sec, fraction)
            if join:
                strong = cur if cur["peak_score"] >= m["peak_score"] else m
                merged[-1] = {
                    "lo": cur["lo"], "hi": m["hi"], "n": cur["n"], "base": cur["base"],
                    "start": cur["start"], "end": m["end"],
                    "peak_time": strong["peak_time"], "peak_score": strong["peak_score"],
                    "thr_start": cur["thr_start"], "thr_end": m["thr_end"],
                }
                continue
        merged.append(m)
    return merged


def _widen_clip(start, end, duration, min_len):
    """Give a very short match some context: widen it evenly around its middle to
    min_len seconds, staying inside the video. Longer clips are left alone."""
    if min_len <= 0 or end - start >= min_len:
        return start, end
    mid = (start + end) / 2
    lo, hi = mid - min_len / 2, mid + min_len / 2
    if lo < 0:
        lo, hi = 0.0, min_len
    if duration and hi > duration:
        lo, hi = max(0.0, duration - min_len), duration
    return lo, hi


def _merge_overlapping(results):
    """Widening a short clip can make it run into its neighbour; join clips that now overlap."""
    out = []
    for r in sorted(results, key=lambda r: (r["path"], r["start"])):
        prev = out[-1] if out else None
        if prev and prev["path"] == r["path"] and r["start"] <= prev["end"]:
            if r["score"] > prev["score"]:
                prev["score"], prev["best_time"] = r["score"], r["best_time"]
            prev["end"] = max(prev["end"], r["end"])
        else:
            out.append(dict(r))
    return out


def _scan_window(path, start, end, t, step, ignore_text=False):
    """Score every frame in [start, end] at `step` spacing. Returns [(time, score), ...].
    With ignore_text, title-card frames get a score of -inf."""
    frames = list(_iter_frames(path, step, start, end))
    if not frames:
        return []
    feats = torch.cat([
        _embed_pil([img for _, img in frames[i:i + 32]])
        for i in range(0, len(frames), 32)
    ])
    scores = (feats @ t.T).squeeze(1).tolist()
    if ignore_text:
        margins = _text_card_margins(feats)
        scores = [float("-inf") if mg > TEXT_CARD_MARGIN else s for s, mg in zip(scores, margins)]
    return [(ft, s) for (ft, _), s in zip(frames, scores)]


def _refine_edges(path, m, t, coarse_step, fine_step, duration, ignore_text=False):
    """Pass 2: place the start and end of a match to within fine_step seconds."""
    start, end = m["start"], m["end"]

    if m["lo"] > 0:       # the match began somewhere between the previous sample and this one
        window = _scan_window(path, max(0.0, start - coarse_step), start, t, fine_step, ignore_text)
        hits = [ft for ft, s in window if s >= m["thr_start"]]
        if hits:
            start = min(hits)

    if m["hi"] < m["n"] - 1:
        window = _scan_window(path, end, end + coarse_step, t, fine_step, ignore_text)
        hits = [ft for ft, s in window if s >= m["thr_end"]]
        if hits:
            end = max(hits)
    elif duration:        # still matching at the last sample, so it runs to the end of the video
        end = max(end, duration)

    return start, end


def search_videos(
    videos,
    query,
    top_n=50,
    top_k=MATCHES_PER_VIDEO,
    coarse_step=COARSE_STEP,
    fine_step=FINE_STEP,
    min_score=None,
    ignore_text=False,
    on_progress=None,
    on_stage=None,
    should_cancel=None,
):
    """Search one or more videos. Returns matches sorted best-first, each running from where
    the match starts to where it ends:
    {"path", "name", "start", "end", "best_time", "score"} (times in seconds).
    With ignore_text, frames that look like title cards or slides are left out."""
    t = _encode_expanded_query(query)

    videos = [Path(v).resolve() for v in videos]
    infos = {v: _video_info(v) for v in videos}
    videos = [v for v in videos if infos[v] is not None]      # skip unreadable files

    def est_frames(v):
        duration = infos[v][1]
        if duration is None or _video_cache_file(v, coarse_step).exists():
            return 0
        return int(duration / coarse_step) + 1

    total = sum(est_frames(v) for v in videos)

    # ---- Pass 1: coarse scan, then find the stretches that match ----
    if on_stage:
        on_stage("Scanning videos" if len(videos) > 1 else "Scanning video")

    candidates = []
    done = 0
    for v in videos:
        if should_cancel and should_cancel():
            return []

        def on_frames(n, base=done, name=v.name):
            if on_progress:
                on_progress(min(base + n, total) if total else base + n, total, name)

        got = _coarse_embeddings(v, coarse_step, on_frames, should_cancel)
        if got is None:
            return []
        times, feats, was_cached = got
        if not was_cached:
            done += len(times)
        if len(times) == 0:
            continue

        skip = _text_card_flags(feats) if ignore_text else None
        times = times.tolist()
        scores = (feats @ t.T).squeeze(1).tolist()
        matches = _find_matches(times, scores, None, min_score, skip=skip)
        matches = _merge_matches(matches, scores, skip, step=coarse_step)
        matches.sort(key=lambda m: m["peak_score"], reverse=True)
        for m in matches[: top_k or top_n]:
            m["video"] = v
            candidates.append(m)

    # ---- Pass 2: sharpen the edges of the strongest matches ----
    candidates.sort(key=lambda m: m["peak_score"], reverse=True)
    candidates = candidates[:top_n]
    if on_stage:
        on_stage("Refining matches")

    results = []
    for k, m in enumerate(candidates):
        if should_cancel and should_cancel():
            return []
        if on_progress:
            on_progress(k, len(candidates), m["video"].name)
        start, end = _refine_edges(
            m["video"], m, t, coarse_step, fine_step, infos[m["video"]][1], ignore_text
        )
        start, end = _widen_clip(start, end, infos[m["video"]][1], MIN_CLIP_SECONDS)
        results.append({
            "path": str(m["video"]),
            "name": m["video"].name,
            "start": start,
            "end": end,
            "best_time": m["peak_time"],
            "score": float(m["peak_score"]),
        })
    if on_progress and candidates:
        on_progress(len(candidates), len(candidates), "")

    results = _merge_overlapping(results)
    results.sort(key=lambda r: r["score"], reverse=True)
    return results[:top_n]


def debug_scores(video_path, query):
    """Print each sampled frame's score for `query`, and how text-like the frame is.
    Frames marked TEXT are the ones 'Ignore title cards and on-screen text' skips."""
    v = Path(video_path).resolve()
    t = _encode_expanded_query(query)
    times, feats, _ = _coarse_embeddings(v, COARSE_STEP)
    scores = (feats @ t.T).squeeze(1).tolist()
    margins = _text_card_margins(feats)
    for tm, s, mg in zip(times.tolist(), scores, margins):
        print(f"{tm:6.1f}s  {s:+.3f}  text {mg:+.3f}  {'TEXT' if mg > TEXT_CARD_MARGIN else ''}")


def debug_matches(video_path, query, ignore_text=False):
    """Print the matches found in a video before merging, and why each neighbouring pair
    did or didn't merge. Use it to tune MERGE_BRIDGE_SECONDS, MERGE_MAX_SECONDS and
    MATCH_FRACTION. (Chains of merges compare against the already-merged clip, whose
    peak can be higher than the one shown here.)"""
    v = Path(video_path).resolve()
    t = _encode_expanded_query(query)
    times, feats, _ = _coarse_embeddings(v, COARSE_STEP)
    scores = (feats @ t.T).squeeze(1).tolist()
    skip = _text_card_flags(feats) if ignore_text else None
    matches = sorted(_find_matches(times.tolist(), scores, None, skip=skip), key=lambda m: m["start"])

    def clock(sec):
        sec = int(sec)
        return f"{sec // 3600}:{sec // 60 % 60:02d}:{sec % 60:02d}"

    for i, m in enumerate(matches):
        print(f"match {i + 1}: {clock(m['start'])} to {clock(m['end'])}  peak {m['peak_score']:+.3f}")
        if i + 1 < len(matches):
            join, why = _merge_reason(m, matches[i + 1], scores, skip, COARSE_STEP,
                                      MERGE_BRIDGE_SECONDS, MERGE_MAX_SECONDS, MATCH_FRACTION,
                                      explain=True)
            print(f"   {'MERGES' if join else 'stays separate'} with the next: {why}")
    print(f"{len(matches)} matches before merging, "
          f"{len(_merge_matches(matches, scores, skip))} after")