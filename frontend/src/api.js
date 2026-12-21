import { folderSections } from "./utils/results"

export function postJSON(url, body) {
    return fetch(url, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
    })
}

const MESSAGES = {
    job_already_running: "Another job is still running. Wait for it to finish or cancel it.",
    no_videos_found: "No videos were found in that folder.",
    empty_query: "Enter a description first.",
}

export const describeError = (code, fallback = "Something went wrong.") =>
    MESSAGES[code] || code || fallback

// Opens the server's file or folder dialog. Returns the chosen path, or null.
export async function pickPath(kind) {
    const res = await fetch(`/pick-path?mode=${kind}`)
    if (res.status === 409) return null          // a dialog is already open
    const data = await res.json()
    return data.path || null
}

export async function cancelJob(jobId) {
    await fetch(`/cancel-job/${jobId}`, { method: "POST" })
}

// The output folders of the latest sort / find job, as gallery sections
export async function loadOutputSections() {
    const res = await fetch("/gallery")
    const data = await res.json()
    return folderSections(data.folders)
}
