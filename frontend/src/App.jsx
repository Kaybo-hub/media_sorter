import { useState } from "react";
import FolderPicker from './components/FolderPicker'
import SortControls from './components/SortControls'
import ProgressBar from './components/ProgressBar'
import Gallery from './components/Gallery'

function App() {
  const [source, setSource] = useState("")
  const [destination, setDestination] = useState("")
  const [media, setMedia] = useState("")
  const [search, setSearch] = useState("")

  const [jobId, setJobId] = useState(null)
  const [jobStatus, setJobStatus] = useState("idle") // idle, pending, running, done, cancelled
  const [progress, setProgress] = useState({current: 0, total: 0, filename: ""})
  const [errorMsg, setErrorMsg] = useState(null)

  return (
    <div>
      <h1>Media Sorter</h1>
      <FolderPicker
        source={source} setSource={setSource}
        destination={destination} setDestination={setDestination}
        media={media} setMedia={setMedia}
        search={search} setSearch={setSearch}
      />
      <SortControls
        source={source}
        destination={destination}
        media={media}
        jobStatus={jobStatus}
        jobId={jobId}
        onJobStart={(id) => {
          setJobId(id)
          setJobStatus("pending")
          setProgress({ current: 0, total: 0 })
          setErrorMsg(null)
        }}
        onProgress={(current, total, filename) => {
          setProgress({ current, total, filename })
          setJobStatus("running")
        }}
        onDone={() => setJobStatus("done")}
        onError={(msg) => {
          setJobStatus("error")
          setErrorMsg(msg)
        }}
        onCancel={() => setJobStatus("cancelled")}
      />
      <ProgressBar
        jobStatus={jobStatus}
        progress={progress}
        errorMsg={errorMsg}
      />
      <Gallery jobStatus={jobStatus} />
    </div>
  )
}

export default App