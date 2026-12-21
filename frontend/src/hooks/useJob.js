import { useCallback, useEffect, useRef, useState } from "react"
import { cancelJob, describeError, postJSON } from "../api"

const IDLE = { status: "idle", progress: 0, total: 0, stage: "", filename: "", error: null }
const FINISHED = ["done", "cancelled", "error"]

// Starts a server job and polls it every 500 ms.
// run() resolves with the final job status ({ status, results, ... }),
// or null if the job could not be started.
export default function useJob() {
    const [job, setJob] = useState(IDLE)
    const jobId = useRef(null)
    const timer = useRef(null)
    const alive = useRef(true)

    useEffect(() => {
        alive.current = true
        return () => {
            alive.current = false
            clearInterval(timer.current)
        }
    }, [])

    const update = useCallback((next) => {
        if (alive.current) setJob(next)
    }, [])

    const run = useCallback(async (url, body, label = "Working") => {
        update({ ...IDLE, status: "pending", stage: label })

        let data
        try {
            const res = await postJSON(url, body)
            data = await res.json()
            if (!res.ok) {
                update({ ...IDLE, status: "error", error: describeError(data.error, "Could not start the job.") })
                return null
            }
        } catch (err) {
            update({ ...IDLE, status: "error", error: "Could not reach the server." })
            return null
        }

        const id = data.job_id
        jobId.current = id

        return new Promise((resolve) => {
            clearInterval(timer.current)
            timer.current = setInterval(async () => {
                try {
                    const res = await fetch(`/job-status/${id}`)
                    const s = await res.json()
                    if (!s.status) throw new Error(s.error || "Unknown job")

                    update({
                        status: s.status,
                        progress: s.progress ?? 0,
                        total: s.total ?? 0,
                        stage: s.stage || label,
                        filename: s.filename || "",
                        error: s.error || null,
                    })
                    if (FINISHED.includes(s.status)) {
                        clearInterval(timer.current)
                        jobId.current = null
                        resolve(s)
                    }
                } catch (err) {
                    clearInterval(timer.current)
                    jobId.current = null
                    update({ ...IDLE, status: "error", error: "Lost connection to the server." })
                    resolve({ status: "error", error: "Lost connection to the server." })
                }
            }, 500)
        })
    }, [update])

    const cancel = useCallback(async () => {
        if (jobId.current) await cancelJob(jobId.current)
    }, [])

    const reset = useCallback(() => update(IDLE), [update])
    const isRunning = job.status === "pending" || job.status === "running"

    return { job, run, cancel, reset, isRunning }
}
