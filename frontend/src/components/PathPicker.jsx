import { useState } from "react"
import { pickPath } from "../api"

// A button that opens the server's file/folder dialog, and the path it returned.
// kind: "folder" | "media" (a photo or video) | "video"
function PathPicker({ label, kind = "folder", value, onChange, disabled, emptyText = "No folder chosen" }) {
    const [opening, setOpening] = useState(false)

    async function choose() {
        setOpening(true)
        try {
            const path = await pickPath(kind)
            if (path) onChange(path)
        } catch (err) {
            console.error("Could not open the file picker:", err)
        } finally {
            setOpening(false)
        }
    }

    return (
        <div className="pick-row">
            <button type="button" className="secondary" onClick={choose} disabled={disabled || opening}>
                {label}
            </button>
            <span className={"path" + (value ? " set" : "")} title={value || ""}>
                {value || emptyText}
            </span>
        </div>
    )
}

export default PathPicker
