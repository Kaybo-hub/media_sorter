import FaceJobPanel from "./FaceJobPanel"

const FIELDS = [
    { key: "source", label: "Choose input folder" },
    { key: "destination", label: "Choose output folder" },
]

function SortPanel(props) {
    return (
        <FaceJobPanel
            id="sort"
            title="Sort"
            lead="Group every photo and video in a folder by the people in it. Each person gets their own subfolder in the output folder."
            fields={FIELDS}
            endpoint="/sort-media"
            verb="Sorting"
            runLabel="Sort faces"
            {...props}
        />
    )
}

export default SortPanel
