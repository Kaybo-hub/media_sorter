import { useCallback, useState } from "react"
import useJob from "./useJob"
import { describeError, postJSON } from "../api"

// Prompt search over photos and/or videos.
//   search({ photos, videos, source, video, query, topN, threshold, ignoreText })
//   photos: boolean          videos: "none" | "one" | "all"
// Photos need an index of the folder (a job, only the first time). Videos are always a job.
// Results: { photos, videos }, each an array or null when that kind wasn't searched.
export default function useMediaSearch() {
    const { job, run, cancel, reset, isRunning } = useJob()
    const [searching, setSearching] = useState(false)
    const [error, setError] = useState(null)
    const [results, setResults] = useState(null)

    // Photo results, or null if it failed or was cancelled
    const searchPhotos = useCallback(async ({ source, query, topN, threshold, ignoreText }) => {
        const body = { source, query, top_n: topN, ignore_text: ignoreText, threshold }
        let res = await postJSON("/search", body)
        let data = await res.json()

        if (res.status === 409 && data.error === "folder_not_indexed") {
            const finished = await run("/index-folder", { source }, "Indexing photos")
            if (!finished || finished.status !== "done") return null
            res = await postJSON("/search", body)
            data = await res.json()
        }

        if (!res.ok) {
            setError(describeError(data.error, "Search failed."))
            return null
        }
        return data.results
    }, [run])

    // Video clips, or null if it failed or was cancelled
    const searchVideos = useCallback(async ({ videos, source, video, query, topN, threshold, ignoreText }) => {
        const body = { query, top_n: topN, ignore_text: ignoreText, min_score: threshold }
        if (videos === "one") body.video = video
        else body.source = source

        const finished = await run("/search-videos", body, "Scanning videos")
        if (!finished || finished.status !== "done") return null
        return finished.results ?? []
    }, [run])

    const search = useCallback(async (opts) => {
        setSearching(true)
        setError(null)
        setResults(null)
        reset()
        try {
            const photos = opts.photos ? await searchPhotos(opts) : null
            if (opts.photos && !photos) return

            const videos = opts.videos !== "none" ? await searchVideos(opts) : null

            // If the video half failed, still show the photos that were found
            if (photos || videos) setResults({ photos, videos })
        } catch (err) {
            console.error(err)
            setError("Something went wrong: " + err.message)
        } finally {
            setSearching(false)
        }
    }, [reset, searchPhotos, searchVideos])

    return { job, cancel, isRunning, searching, error, results, search }
}
