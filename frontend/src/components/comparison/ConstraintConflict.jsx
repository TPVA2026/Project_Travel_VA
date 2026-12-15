import { Link } from 'react-router-dom'
import Icon from '../common/Icon.jsx'

// Exact figures on purpose: rounding to 100k could suggest a budget that is still too low.
const FIELDS = {
  'budget.amount': { label: 'Budget', unit: 'VND' },
  'limits.maxTravelTimeMinutes': { label: 'Maximum travel time', unit: 'minutes' },
  'limits.maxDistanceKm': { label: 'Maximum travel distance', unit: 'km' },
}

function changeText(change) {
  const field = FIELDS[change?.field]
  if (!field || !Number.isFinite(change.from) || !Number.isFinite(change.to)) return null
  const amount = (value) =>
    `${value.toLocaleString('en-US', { maximumFractionDigits: 1 })} ${field.unit}`
  const label = change.scope === 'perPerson' ? `${field.label} per person` : field.label
  const qualifier = change.atLeast ? 'at least ' : change.estimated ? 'about ' : ''
  return `${label}: ${amount(change.from)} → ${qualifier}${amount(change.to)}`
}

/**
 * M4-10: why no plan is feasible and which limits the user could relax.
 * Display only: limits change only when the user edits and resubmits the trip.
 */
export default function ConstraintConflict({ conflict, candidates = [] }) {
  if (!conflict?.userMessage) return null
  const titles = new Map(
    candidates.map((candidate) => [candidate.planId, candidate.plan?.title])
  )
  const options = (conflict.adjustOptions || [])
    .map((option) => ({ ...option, texts: (option.changes || []).map(changeText) }))
    // An option missing one of its changes would promise too much, so drop it whole.
    .filter((option) => option.texts.length > 0 && option.texts.every(Boolean))

  return (
    <div className="constraint-conflict" role="status">
      <p>{conflict.userMessage}</p>
      {options.length > 0 && (
        <>
          <h3>What you could change</h3>
          <ul>
            {options.map((option, index) => (
              <li key={option.planId || index}>
                <strong>For {titles.get(option.planId) || `plan ${index + 1}`}</strong>
                {option.texts.map((text) => (
                  <span key={text}>{text}</span>
                ))}
                {!option.resolvesPlan && (
                  <span className="muted small">
                    This plan also has other problems, so this change alone is not enough.
                  </span>
                )}
              </li>
            ))}
          </ul>
        </>
      )}
      {conflict.askUser && (
        <Link to="/" className="btn btn-primary">
          Edit trip details
          <Icon name="arrowRight" size={15} />
        </Link>
      )}
    </div>
  )
}
