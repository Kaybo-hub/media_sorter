import { useCallback, useState } from "react"
import Tile from "./Tile"
import MediaModal from "./MediaModal"

// The results layout: titled sections of thumbnails, with a modal viewer.
//   sections  [{ key, title, items, hint?, empty? }]  (null = nothing to show yet)
//   emptyText shown when there are no sections at all
function Gallery({ sections, emptyText = "No matching media was found." }) {
    const [open, setOpen] = useState(null)
    const close = useCallback(() => setOpen(null), [])

    if (sections === null || sections === undefined) return null
    if (sections.length === 0) {
        return <div className="results"><p className="note">{emptyText}</p></div>
    }

    return (
        <div className="results">
            <MediaModal item={open} onClose={close} />
            {sections.map((section) => (
                <section className="group" key={section.key}>
                    <h3>{section.title}<span>{section.items.length}</span></h3>
                    {section.items.length === 0 ? (
                        <p className="note">{section.empty ?? "Nothing to show."}</p>
                    ) : (
                        <>
                            {section.hint && <p className="hint">{section.hint}</p>}
                            <div className="grid">
                                {section.items.map((item) => (
                                    <Tile key={item.key} item={item} onOpen={setOpen} />
                                ))}
                            </div>
                        </>
                    )}
                </section>
            ))}
        </div>
    )
}

export default Gallery
