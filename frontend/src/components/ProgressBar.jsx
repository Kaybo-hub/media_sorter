function ProgressBar({ jobStatus, progress, errorMsg}) {
    if (jobStatus === "idle") return null

    const percent = progress.total > 0
        ? Math.round((progress.current / progress.total) * 100)
        : 0

    const label = {
        pending: "Starting...",
        running: `Processing... ${progress.current} / ${progress.total}`,
        done: "Done!",
        cancelled: "Cancelled.",
        error: `Error: ${errorMsg}`,
    }[jobStatus] ?? ""
    return (
        <div>
            <p>{label}</p>
            {jobStatus === "running" && progress.filename && (
                <p id="filename">{truncateFilename(progress.filename)}</p>
            )}
            <progress value={jobStatus === "done" ? 100 : percent} max="100" />
        </div>
    )
}

function truncateFilename(filename, maxLength = 30){
    if (!filename) return ""

    const lastDot = filename.lastIndexOf(".")
    const name = lastDot !== -1 ? filename.slice(0, lastDot) : filename
    const ext = lastDot !== -1 ? filename.slice(lastDot) : ""

    if (name.length <= maxLength) return filename

    return name.slice(0, maxLength) + "..." + ext
}

export default ProgressBar