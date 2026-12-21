import Field from "./Field"

// The query, how many results to show, and the minimum score
function SearchFields({ query, setQuery, topN, setTopN, minScore, setMinScore, onSubmit }) {
    return (
        <>
            <div className="field-row" style={{ marginTop: 14 }}>
                <Field id="query" label="What to find">
                    <input
                        type="text"
                        id="query"
                        value={query}
                        placeholder="a photo of a dog"
                        autoComplete="off"
                        onChange={(e) => setQuery(e.target.value)}
                        onKeyDown={(e) => { if (e.key === "Enter") onSubmit() }}
                    />
                </Field>
                <Field id="topn" label="Results to show" narrow>
                    <input
                        type="number"
                        id="topn"
                        value={topN}
                        min="1"
                        max="500"
                        onChange={(e) => setTopN(e.target.value)}
                    />
                </Field>
                <Field id="minscore" label="Minimum score" narrow>
                    <input
                        type="number"
                        id="minscore"
                        value={minScore}
                        step="0.01"
                        onChange={(e) => setMinScore(e.target.value)}
                    />
                </Field>
            </div>
            <p className="hint">{'Write it like a caption: Ex. "a photo of a dog" works better than "dog".'}</p>
            <p className="hint">
                Results below the minimum score are hidden. Scores near or below 0 are not real matches.
                Lower the minimum if good results disappear, or clear the box to see everything.
            </p>
        </>
    )
}

export default SearchFields
