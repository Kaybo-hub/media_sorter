import { useState, useEffect } from 'react'

function ImageCard({ src, onClick }) {
    const [loaded, setLoaded] = useState(false)

    return (
        <div style={{ width: "150px", height: "150px", background: "#2a2a2a" }}>
            <img
                src={src}
                onClick={onClick}
                className="gallery-thumb"
                loading="lazy"
                onLoad={() => setLoaded(true)}
                onError={e => e.target.style.display = "none"}
                style={{
                    width: "150px",
                    height: "150px",
                    objectFit: "cover",
                    cursor: "pointer",
                    opacity: loaded ? 1 : 0,
                    transition: "opacity 0.2s ease",
                }}
            />
        </div>
    )
}

function VideoCard({ src, onClick }) {
    return (
        <div
            onClick={onClick}
            style={{
                width: "150px",
                height: "150px",
                background: "#2a2a2a",
                cursor: "pointer",
                position: "relative",
                overflow: "hidden",
            }}
        >
            <video
                src={src}
                style={{ width: "150px", height: "150px", objectFit: "cover", pointerEvents: "none" }}
                preload="metadata"
            />
            <div style={{
                position: "absolute",
                inset: 0,
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                background: "rgba(0,0,0,0.3)",
            }}>
                ▶
            </div>
        </div>
    )
}

function MediaCard({ item, onClick }) {
    if (item.type === "video") return <VideoCard src={item.src} onClick={onClick} />
    return <ImageCard src={item.src} onClick={onClick} />
}

function ImageModal({ src, onClose }) {
    useEffect(() => {
        function handleKey(e) {
            if (e.key === "Escape") onClose()
        }
        window.addEventListener("keydown", handleKey)
        return () => window.removeEventListener("keydown", handleKey)
    }, [onClose])

    return (
        <div
            onClick={onClose}
            style={{
                position: "fixed",
                inset: 0,
                background: "rgba(0,0,0,0.85)",
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                zIndex: 1000,
                cursor: "pointer",
            }}
        >
            <img
                src={src}
                onClick={e => e.stopPropagation()}
                style={{
                    maxWidth: "90vw",
                    maxHeight: "90vh",
                    objectFit: "contain",
                    cursor: "default",
                }}
            />
        </div>
    )
}

function VideoModal({ src, onClose }) {
    useEffect(() => {
        function handleKey(e) {
            if (e.key === "Escape") onClose()
        }
        window.addEventListener("keydown", handleKey)
        return () => window.removeEventListener("keydown", handleKey)
    }, [onClose])

    return (
        <div
            onClick={onClose}
            style={{
                position: "fixed",
                inset: 0,
                background: "rgba(0,0,0,0.85)",
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                zIndex: 1000,
                cursor: "pointer",
            }}
        >
            <video
                src={src}
                controls
                autoPlay
                onClick={e => e.stopPropagation()}
                style={{
                    maxWidth: "90vw",
                    maxHeight: "90vh",
                    cursor: "default",
                }}
            />
        </div>
    )
}

function MediaModal({ item, onClose }) {
    if (!item) return null
    if (item.type === "video") return <VideoModal src={item.src} onClose={onClose} />
    return <ImageModal src={item.src} onClose={onClose} />
}

function Gallery({ jobStatus }) {
    const [folders, setFolders] = useState({})
    const [selectedFolder, setSelectedFolder] = useState(null)
    const [selectedItem, setSelectedItem] = useState(null)

    async function loadGallery() {
        try {
            const response = await fetch('/gallery')
            const data = await response.json()
            setFolders(data.folders)
        } catch (err) {
            console.error("Gallery load failed:", err)
        }
    }

    useEffect(() => { loadGallery() }, [])

    useEffect(() => {
        if (jobStatus === "done") loadGallery()
    }, [jobStatus])

    useEffect(() => {
        const folderNames = Object.keys(folders)
        if (folderNames.length > 0 && !selectedFolder) {
            setSelectedFolder(folderNames[0])
        }
    }, [folders])

    const folderNames = Object.keys(folders)

    if (folderNames.length === 0) {
        return <p>No sorted images yet.</p>
    }

    const currentItems = selectedFolder ? folders[selectedFolder] ?? [] : []

    return (
        <div>
            <MediaModal item={selectedItem} onClose={() => setSelectedItem(null)} />

            <div style={{ display: "flex", gap: "8px", flexWrap: "wrap" }}>
                <button onClick={loadGallery}>Refresh</button>
                {folderNames.map(name => (
                    <button
                        key={name}
                        onClick={() => setSelectedFolder(name)}
                        disabled={selectedFolder === name}
                    >
                        {name} ({folders[name].length})
                    </button>
                ))}
            </div>

            <h3>{selectedFolder}</h3>
            <div style={{ 
                display: "flex",
                flexWrap: "wrap",
                justifyContent: "center",
                gap: "8px",
            }}>
                {currentItems.map(item => (
                    <MediaCard
                        key={item.src}
                        item={item}
                        onClick={() => setSelectedItem(item)}
                    />
                ))}
            </div>
        </div>
    )
}

export default Gallery