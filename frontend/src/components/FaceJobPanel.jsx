import { useEffect, useState } from "react"
import Panel from "./Panel"
import PathPicker from "./PathPicker"
import Checkbox from "./Checkbox"
import JobProgress from "./JobProgress"
import Gallery from "./Gallery"
import useSortJob from "../hooks/useSortJob"

// Shared by "Sort by faces" and "Find a person": pick some paths, run a job,
// then show the grouped output folders.
//   fields: [{ key, label, kind?, emptyText? }]; the keys are sent to the server as-is
function FaceJobPanel({ id, title, lead, fields, endpoint, verb, runLabel, active, locked, onBusy }) {
    const [paths, setPaths] = useState({})
    const [move, setMove] = useState(false)
    const { job, isRunning, cancel, sections, start } = useSortJob(endpoint, verb)

    useEffect(() => { onBusy(id, isRunning) }, [id, isRunning, onBusy])

    const disabled = isRunning || locked
    const ready = fields.every((f) => paths[f.key])

    return (
        <Panel
            id={id}
            title={title}
            active={active}
            after={
                <>
                    <JobProgress job={job} onCancel={cancel} />
                    <Gallery sections={sections} />
                </>
            }
        >
            <p className="lead">{lead}</p>
            {fields.map((f) => (
                <PathPicker
                    key={f.key}
                    label={f.label}
                    kind={f.kind}
                    emptyText={f.emptyText}
                    value={paths[f.key]}
                    disabled={disabled}
                    onChange={(path) => setPaths((p) => ({ ...p, [f.key]: path }))}
                />
            ))}
            <div className="actions">
                <Checkbox checked={move} onChange={setMove} disabled={disabled}>
                    Move files instead of copying
                </Checkbox>
                <button
                    type="button"
                    className="primary"
                    disabled={disabled || !ready}
                    onClick={() => start({ ...paths, move })}
                >
                    {runLabel}
                </button>
            </div>
        </Panel>
    )
}

export default FaceJobPanel
