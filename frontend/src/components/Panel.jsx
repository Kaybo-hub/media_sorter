// One tab's content: a fieldset for the form, then whatever follows it (progress, results)
function Panel({ id, title, active, after, children }) {
    return (
        <section
            className="panel"
            id={`panel-${id}`}
            role="tabpanel"
            aria-labelledby={`tab-${id}`}
            hidden={!active}
        >
            <fieldset className="form group-box">
                <legend>{title}</legend>
                {children}
            </fieldset>
            {after}
        </section>
    )
}

export default Panel
