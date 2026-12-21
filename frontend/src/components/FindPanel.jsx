import FaceJobPanel from "./FaceJobPanel"

const FIELDS = [
    { key: "media", label: "Choose reference photo", kind: "media", emptyText: "No photo chosen" },
    { key: "source", label: "Choose input folder" },
    { key: "destination", label: "Choose output folder" },
]

function FindPanel(props) {
    return (
        <FaceJobPanel
            id="find"
            title="Find"
            lead="Choose a photo of one person. Every photo and video of them in the input folder goes to the output folder."
            fields={FIELDS}
            endpoint="/find-media"
            verb="Searching"
            runLabel="Find person"
            {...props}
        />
    )
}

export default FindPanel
