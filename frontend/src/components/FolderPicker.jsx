import { useState } from "react"

function FolderPicker({source, setSource, destination, setDestination, media, setMedia, search, setSearch }) {
    const [dialogueOpen, setDialogueOpen] = useState(false)

    async function chooseDirectory(displayId, mode, targetSetter) {
        if (dialogueOpen) return

        setDialogueOpen(true)

        try {
            const response = await fetch(`/pick-path?mode=${mode}`)

            if (response.status === 409) return

            const data = await response.json()

            if (data.path) {
                targetSetter(data.path)
                document.getElementById(displayId).innerText = "Selected: " + data.path
            }
        } catch (error) {
            console.error("Error fetching directory:", error)
        } finally {
            setDialogueOpen(false)
        }
    }

    return (
        <div>
            <div>
                <form>
                    <label for="search">Search for objects in media *Separate by commas*.</label>
                    <input
                        type="text" 
                        id="search"
                        value={search}
                        onChange={(e) => setSearch(e.target.value)}
                    />
                </form>
            </div>
            <button 
                onClick={() => chooseDirectory('input-display', 'folder', setSource)}
                disabled={dialogueOpen}
            >
                Select Input Directory
            </button>
            <p id="input-display">{source || "No folder selected"}</p>

            <button 
                onClick={() => chooseDirectory('output-display', 'folder', setDestination)}
            >
                Select Output Directory
            </button>
            <p id="output-display">{destination || "No folder selected"}</p>
            
            <button 
                onClick={() => chooseDirectory('find-display', 'media', setMedia)}
            >
                Select Person Directory
            </button>
            <p id="find-display">{media || "No folder selected"}</p>
        </div>
    )
}

export default FolderPicker