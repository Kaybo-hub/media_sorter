// 75 -> "1:15", 3725 -> "1:02:05"
export function fmtTime(sec) {
    const total = Math.max(0, Math.round(sec))
    const h = Math.floor(total / 3600)
    const m = Math.floor((total % 3600) / 60)
    const s = total % 60
    const pad = (n) => String(n).padStart(2, "0")
    return h ? `${h}:${pad(m)}:${pad(s)}` : `${m}:${pad(s)}`
}

export function truncateFilename(filename, maxLength = 30) {
    if (!filename) return ""

    const lastDot = filename.lastIndexOf(".")
    const name = lastDot !== -1 ? filename.slice(0, lastDot) : filename
    const ext = lastDot !== -1 ? filename.slice(lastDot) : ""

    if (name.length <= maxLength) return filename

    return name.slice(0, maxLength) + "..." + ext
}

// Encode each part of a URL path so names with spaces, # or ? still load
export const encodePath = (path) => path.split("/").map(encodeURIComponent).join("/")

export const clamp = (n, lo, hi) => Math.max(lo, Math.min(hi, n))

// "0.03" -> 0.03, "" -> null
export function parseScore(text) {
    const n = parseFloat(text)
    return Number.isFinite(n) ? n : null
}
