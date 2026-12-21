import { useEffect, useMemo, useState } from "react"
import Panel from "./Panel"
import PathPicker from "./PathPicker"
import SearchFields from "./SearchFields"
import ScopeFields from "./ScopeFields"
import JobProgress from "./JobProgress"
import ErrorMessage from "./ErrorMessage"
import Gallery from "./Gallery"
import useMediaSearch from "../hooks/useMediaSearch"
import { searchSections } from "../utils/results"
import { clamp, parseScore } from "../utils/format"

function SearchPanel({ active, locked, onBusy }) {
    const [source, setSource] = useState("")
    const [video, setVideo] = useState("")
    const [query, setQuery] = useState("")
    const [topN, setTopN] = useState("50")
    const [minScore, setMinScore] = useState("0.03")
    const [photos, setPhotos] = useState(true)
    const [videos, setVideos] = useState("none")          // "none" | "one" | "all"
    const [ignoreText, setIgnoreText] = useState(false)
    const [sortBy, setSortBy] = useState("score")         // "score" | "time"

    const { job, cancel, isRunning, searching, error, results, search } = useMediaSearch()
    const busy = searching || isRunning
    useEffect(() => { onBusy("search", busy) }, [busy, onBusy])

    const needsFolder = photos || videos === "all"
    const needsVideo = videos === "one"
    const disabled = busy || locked
    const ready =
        Boolean(query.trim()) &&
        (photos || videos !== "none") &&
        (!needsFolder || Boolean(source)) &&
        (!needsVideo || Boolean(video))

    // Re-sorting only reorders the clips already found; it never searches again
    const sections = useMemo(() => searchSections(results, sortBy), [results, sortBy])

    function run() {
        if (disabled || !ready) return
        search({
            photos,
            videos,
            source,
            video,
            query: query.trim(),
            topN: clamp(parseInt(topN, 10) || 50, 1, 500),
            threshold: parseScore(minScore),
            ignoreText,
        })
    }

    return (
        <Panel
            id="search"
            title="Search"
            active={active}
            after={
                <>
                    <ErrorMessage message={error} />
                    <JobProgress job={job} onCancel={cancel} />
                    <Gallery sections={sections} />
                </>
            }
        >
            <p className="lead">Describe what you want to find.</p>
            {needsFolder && (
                <PathPicker
                    label="Choose folder to search"
                    value={source}
                    onChange={setSource}
                    disabled={disabled}
                />
            )}
            {needsVideo && (
                <PathPicker
                    label="Choose video to search"
                    kind="video"
                    value={video}
                    onChange={setVideo}
                    disabled={disabled}
                    emptyText="No video chosen"
                />
            )}
            <SearchFields
                query={query} setQuery={setQuery}
                topN={topN} setTopN={setTopN}
                minScore={minScore} setMinScore={setMinScore}
                onSubmit={run}
            />
            <ScopeFields
                photos={photos} setPhotos={setPhotos}
                videos={videos} setVideos={setVideos}
                sortBy={sortBy} setSortBy={setSortBy}
                ignoreText={ignoreText} setIgnoreText={setIgnoreText}
                disabled={disabled}
            />
            <div className="actions">
                <span />
                <button type="button" className="primary" disabled={disabled || !ready} onClick={run}>
                    Search
                </button>
            </div>
        </Panel>
    )
}

export default SearchPanel
