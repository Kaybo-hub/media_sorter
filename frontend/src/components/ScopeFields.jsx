import Field from "./Field"
import Checkbox from "./Checkbox"

// What to search (photos, videos), how to order clips, and the title-card filter
function ScopeFields({
    photos, setPhotos, videos, setVideos, sortBy, setSortBy, ignoreText, setIgnoreText, disabled,
}) {
    return (
        <>
            <div className="field-row" style={{ marginTop: 14 }}>
                <Field id="scope-videos" label="Videos">
                    <select
                        id="scope-videos"
                        value={videos}
                        disabled={disabled}
                        onChange={(e) => setVideos(e.target.value)}
                    >
                        <option value="none">Don&apos;t search videos</option>
                        <option value="one">Search one video</option>
                        <option value="all">Search every video in the folder (slower)</option>
                    </select>
                </Field>
                <Field id="sort-clips" label="Sort clips by">
                    <select id="sort-clips" value={sortBy} onChange={(e) => setSortBy(e.target.value)}>
                        <option value="score">Score (best first)</option>
                        <option value="time">Time in video</option>
                    </select>
                </Field>
            </div>

            <div className="search-options">
                <Checkbox checked={photos} onChange={setPhotos} disabled={disabled}>Search photos</Checkbox>
                {videos !== "none" && (
                    <p className="hint">
                        Videos are scanned once per second, then the best moments are checked more closely.
                        The first scan of a long video can take a few minutes. Searching the same video again is quick.
                    </p>
                )}
                <Checkbox
                    checked={ignoreText}
                    onChange={setIgnoreText}
                    disabled={disabled}
                    style={{ marginTop: 14 }}
                >
                    Ignore title cards and on-screen text
                </Checkbox>
                <p className="hint">
                    {'Skips frames that are mostly text, like title slides, so searching for "gorilla" doesn\'t return a card with the word on it. Turn it off if you\'re searching for text itself.'}
                </p>
            </div>
        </>
    )
}

export default ScopeFields
