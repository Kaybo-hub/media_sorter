import { truncateFilename } from "../utils/format"

function label(job) {
    const stage = job.stage || "Working"
    switch (job.status) {
        case "pending": return `${stage}…`
        case "running": return job.total > 0 ? `${stage}… ${job.progress} of ${job.total}` : `${stage}…`
        case "done": return "Done"
        case "cancelled": return "Cancelled"
        default: return ""
    }
}

function JobProgress({ job, onCancel }) {
    if (job.status === "idle") return null
    if (job.status === "error") return <p className="error" role="alert">{job.error}</p>

    const running = job.status === "pending" || job.status === "running"
    const percent = job.total > 0 ? Math.round((job.progress / job.total) * 100) : 0

    return (
        <div className="job">
            <div className="job-head">
                <span className="job-label">{label(job)}</span>
                {running && (
                    <button type="button" className="secondary small" onClick={onCancel}>Cancel</button>
                )}
            </div>
            <progress max="100" value={job.status === "done" ? 100 : percent} />
            <p className="job-file">{running ? truncateFilename(job.filename) : ""}</p>
        </div>
    )
}

export default JobProgress
