function Tabs({ tabs, active, onChange }) {
    function onKeyDown(e, i) {
        if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return
        const step = e.key === "ArrowRight" ? 1 : -1
        const next = tabs[(i + step + tabs.length) % tabs.length].id
        onChange(next)
        requestAnimationFrame(() => document.getElementById(`tab-${next}`)?.focus())
    }

    return (
        <div role="tablist" aria-label="Mode">
            {tabs.map((t, i) => (
                <button
                    key={t.id}
                    type="button"
                    role="tab"
                    id={`tab-${t.id}`}
                    aria-controls={`panel-${t.id}`}
                    aria-selected={active === t.id}
                    tabIndex={active === t.id ? 0 : -1}
                    onClick={() => onChange(t.id)}
                    onKeyDown={(e) => onKeyDown(e, i)}
                >
                    {t.label}
                </button>
            ))}
        </div>
    )
}

export default Tabs
