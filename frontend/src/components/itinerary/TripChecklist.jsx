import Icon from '../common/Icon.jsx'

export default function TripChecklist({ items, checked, onToggle, sectionRef, id = 'trip-checklist' }) {
  const total = items.length
  const done = items.filter((item) => Boolean(checked[item.key])).length

  return (
    <details
      id={id}
      ref={sectionRef}
      className="selected-disclosure trip-checklist selected-wide"
    >
      <summary className="selected-disclosure-summary">
        <span className="selected-disclosure-icon" aria-hidden="true">
          <Icon name="check" size={18} />
        </span>
        <span className="selected-disclosure-copy">
          <span className="selected-disclosure-title" id="trip-checklist-title">
            Pre-trip checklist
          </span>
          <span className="selected-disclosure-sub">
            Confirm prices, opening hours, and travel times before you go
          </span>
        </span>
        <span className="selected-disclosure-badge">
          {done} of {total} checked
        </span>
        <Icon name="chevronDown" size={17} className="selected-disclosure-chevron" />
      </summary>

      <div className="selected-disclosure-body">
        {total === 0 ? (
          <p className="checklist-empty">No preparation checks apply to this plan.</p>
        ) : (
          <ul className="checklist-list">
            {items.map((item) => {
              const isChecked = Boolean(checked[item.key])
              return (
                <li key={item.key}>
                  <label className={`checklist-item${isChecked ? ' is-checked' : ''}`}>
                    <input
                      type="checkbox"
                      className="checklist-input"
                      checked={isChecked}
                      onChange={() => onToggle(item.key)}
                    />
                    <span className="checklist-box" aria-hidden="true">
                      <Icon name="check" size={14} />
                    </span>
                    <span className="checklist-copy">
                      <strong>{item.title}</strong>
                      <span>{item.description}</span>
                    </span>
                    <span className={`checklist-state${isChecked ? ' is-checked' : ''}`}>
                      {isChecked ? 'Checked' : 'To do'}
                    </span>
                  </label>
                </li>
              )
            })}
          </ul>
        )}

        <p className="checklist-footnote">
          Your checkmarks track personal preparation only. They do not verify prices, schedules, or
          travel routes.
        </p>
      </div>
    </details>
  )
}
