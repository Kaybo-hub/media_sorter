import { useState } from "react"

function SortControls({ source, destination, media, search, jobStatus, jobId, onJobStart, onProgress, onDone, onError, onCancel }) {
    const [move, setMove] = useState(false)

    const isRunning = jobStatus === "pending" || jobStatus === "running"
    const canSort = source && destination && !isRunning
    const canFind = source && destination && media && !isRunning
    const canSearch = source && destination && search && !isRunning

    async function cancelJob() {
        if (!jobId) return
        await fetch(`/cancel-job/${jobId}`, { method: "POST" })
    }

    function startPolling(job_id) {
        const interval = setInterval(async () => {
            try {
                const response = await fetch(`/job-status/${job_id}`);
                const data = await response.json();

                // Update the bar
                if (data.total > 0) {
                    onProgress(data.progress, data.total, data.filename)
                }

                // Check if we're done
                if (data.status === "done") {
                    clearInterval(interval);
                    onDone()
                }

                if (data.status === "error") {
                    clearInterval(interval);
                   onError(data.error)
                }
                
                if (data.status === "cancelled"){
                    clearInterval(interval)
                    onCancel()
                }

            } catch (err) {
                clearInterval();
                onError(err.message)
            }
        }, 500); // poll every 500ms
    }

    async function runSortMedia() {
        const response = await fetch('/sort-media', {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ source, destination, move })
        });
        
        if (response.status === 409) return

        const data = await response.json()
        onJobStart(data.job_id)
        startPolling(data.job_id)
    }

    async function runFindMedia() {
        const response = await fetch('/find-media', {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ media, source, destination, move })
        });

        if (response.status === 409) return

        const data = await response.json();

        onJobStart(data.job_id)
        startPolling(data.job_id)
    }

    async function runSearchMedia() {
        const response = await fetch('/search-media', {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ search, source, destination, move })
        });

        if (response.status === 409) return

        const data = await response.json();

        onJobStart(data.job_id)
        startPolling(data.job_id)
    }

    return (
        <div>
            <div>
                <input 
                    type="checkbox" 
                    id="moveToggle"
                    checked={move}
                    onChange={e => setMove(e.target.checked)}
                />
                <label htmlFor="moveToggle">Move files?</label> 
            </div>
            
            <button onClick={ runSortMedia } disabled={!canSort}>
                Sort Media
            </button>

            <button onClick={ runFindMedia } disabled={!canFind}>
                Sort By Person   
            </button>

            <button onClick={ runSearchMedia } disabled={!canSearch}>
                Search For Objects   
            </button>

            <button onClick={ cancelJob } disabled={!isRunning}>
                Cancel
            </button>
        </div>
    )
}

export default SortControls