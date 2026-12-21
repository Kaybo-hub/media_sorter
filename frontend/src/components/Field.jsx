// A labelled form control. `narrow` gives it a fixed width instead of growing.
function Field({ id, label, narrow, children }) {
    return (
        <div className={"field " + (narrow ? "narrow" : "grow")}>
            <label htmlFor={id}>{label}</label>
            {children}
        </div>
    )
}

export default Field
