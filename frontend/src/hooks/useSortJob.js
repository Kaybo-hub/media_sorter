import { useCallback, useState } from "react"
import useJob from "./useJob"
import { loadOutputSections } from "../api"

// A sort or find-person job, then the grouped output folders for the gallery
export default function useSortJob(endpoint, verb) {
    const { job, run, cancel, isRunning } = useJob()
    const [sections, setSections] = useState(null)

    const start = useCallback(async (body) => {
        setSections(null)
        const finished = await run(endpoint, body, verb)
        if (finished && (finished.status === "done" || finished.status === "cancelled")) {
            try {
                setSections(await loadOutputSections())
            } catch (err) {
                console.error("Gallery load failed:", err)
                setSections([])
            }
        }
    }, [endpoint, verb, run])

    return { job, isRunning, cancel, sections, start }
}
