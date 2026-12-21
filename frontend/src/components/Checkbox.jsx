function Checkbox({ checked, onChange, disabled, style, children }) {
    return (
        <label className="check" style={style}>
            <input
                type="checkbox"
                checked={checked}
                disabled={disabled}
                onChange={(e) => onChange(e.target.checked)}
            />
            {" "}{children}
        </label>
    )
}

export default Checkbox