import { encodePath } from "./format"

// A gallery item is { key, kind: "image" | "video" | "clip", src, name, ... }.
// A gallery section is { key, title, items, hint?, empty? }.

export function sortClips(clips, by) {
    const copy = [...clips]
    if (by === "time") copy.sort((a, b) => a.path.localeCompare(b.path) || a.start - b.start)
    else copy.sort((a, b) => b.score - a.score)
    return copy
}

// What to put in <img src> / <video src> for an item. A clip plays only its matching stretch.
export function mediaUrl(item) {
    if (item.kind === "clip") return `${item.src}#t=${item.start.toFixed(1)},${item.end.toFixed(1)}`
    return encodePath(item.src)
}

// Videos show a thumbnail image from the server. A <video> element per result would keep
// hundreds of players open at once and can run the browser out of memory.
const folderItem = (it) => ({
    key: it.src, kind: it.type, src: it.src, name: it.src.split("/").pop(),
    thumb: it.thumb ? encodePath(it.thumb) : undefined,
})

const photoItem = (r) => ({
    key: r.src, kind: "image", src: r.src, name: r.name, score: r.score,
})

const clipItem = (r) => ({
    key: `${r.src}#${r.start}`, kind: "clip", src: r.src, name: r.name, path: r.path,
    score: r.score, start: r.start, end: r.end, bestTime: r.best_time, thumb: r.thumb,
})

// Sorted / found output: one section per person folder (response of /gallery)
export function folderSections(folders) {
    return Object.entries(folders || {}).map(([name, items]) => ({
        key: name, title: name, items: items.map(folderItem),
    }))
}

// Prompt search: a Photos section and/or a Videos section
export function searchSections(results, sortBy) {
    if (!results) return null
    const sections = []
    if (results.photos) {
        sections.push({
            key: "photos",
            title: "Photos",
            hint: "Ranked by similarity, so the last few may not contain what you described.",
            empty: "No photos matched. If you expected some, try lowering the minimum score.",
            items: results.photos.map(photoItem),
        })
    }
    if (results.videos) {
        sections.push({
            key: "videos",
            title: "Videos",
            hint: "Each clip runs from where the match starts to where it ends. Click one to play it from the start.",
            empty: "No matching moments found. Try lowering the minimum score.",
            items: sortClips(results.videos, sortBy).map(clipItem),
        })
    }
    return sections
}