import { useCallback, useState } from "react"
import Tabs from "./components/Tabs"
import SortPanel from "./components/SortPanel"
import FindPanel from "./components/FindPanel"
import SearchPanel from "./components/SearchPanel"

const TABS = [
    { id: "sort", label: "Sort by faces" },
    { id: "find", label: "Find a person" },
    { id: "search", label: "Search by prompt" },
]

function App() {
    const [tab, setTab] = useState("sort")

    // The server runs one job at a time, so while one tab is busy the others are locked
    const [busyTab, setBusyTab] = useState(null)
    const reportBusy = useCallback((id, busy) => {
        setBusyTab((current) => (busy ? id : current === id ? null : current))
    }, [])
    const lockedFor = (id) => busyTab !== null && busyTab !== id

    return (
        <div className="wrap">
            <header>
                <h1>Media Sorter</h1>
            </header>

            <Tabs tabs={TABS} active={tab} onChange={setTab} />

            <SortPanel active={tab === "sort"} locked={lockedFor("sort")} onBusy={reportBusy} />
            <FindPanel active={tab === "find"} locked={lockedFor("find")} onBusy={reportBusy} />
            <SearchPanel active={tab === "search"} locked={lockedFor("search")} onBusy={reportBusy} />
        </div>
    )
}

export default App
