import { fmtTime } from "../utils/format"
import { mediaUrl } from "../utils/results"

function Caption({ item }) {
    if (item.score === undefined) return null      // plain gallery items have no caption
    return (
        <figcaption>
            <span title={item.path || item.name}>{item.name}</span>
            <span>{item.score.toFixed(3)}</span>
            {item.kind === "clip" && (
                <span className="when">
                    Match {fmtTime(item.start)} to {fmtTime(item.end)}, best at {fmtTime(item.bestTime)}
                </span>
            )}
        </figcaption>
    )
}

// Photos show themselves. Videos and clips show a server-made still, and only the modal plays them.
const thumbSrc = (item) => (item.kind === "image" ? mediaUrl(item) : item.thumb)

// One thumbnail. Clicking opens it in the modal; the link still works for "open in new tab".
function Tile({ item, onOpen }) {
    const href = item.kind === "clip" ? `${item.src}#t=${item.start.toFixed(1)}` : mediaUrl(item)

    return (
        <figure className="tile" data-type={item.kind === "image" ? "image" : "video"}>
            <a href={href} onClick={(e) => { e.preventDefault(); onOpen(item) }}>
                {thumbSrc(item) && (
                    <img
                        src={thumbSrc(item)}
                        alt={item.name}
                        loading="lazy"
                        onError={(e) => {
                            console.warn("Thumbnail failed to load:", e.currentTarget.src)
                            e.currentTarget.style.display = "none"
                        }}
                    />
                )}
            </a>
            <Caption item={item} />
        </figure>
    )
}

export default Tile
