import { useEffect } from "react"
import { mediaUrl } from "../utils/results"

// Full-size view of an image, video or clip. Click the backdrop or press Escape to close.
function MediaModal({ item, onClose }) {
    useEffect(() => {
        if (!item) return
        const onKey = (e) => { if (e.key === "Escape") onClose() }
        window.addEventListener("keydown", onKey)
        return () => window.removeEventListener("keydown", onKey)
    }, [item, onClose])

    if (!item) return null
    const stop = (e) => e.stopPropagation()

    return (
        <div className="modal" role="dialog" aria-modal="true" aria-label={item.name} onClick={onClose}>
            {item.kind === "image"
                ? <img src={mediaUrl(item)} alt={item.name} onClick={stop} />
                : <video src={mediaUrl(item)} controls autoPlay onClick={stop} />}
        </div>
    )
}

export default MediaModal
