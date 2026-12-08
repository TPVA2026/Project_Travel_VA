import { fmtMoney } from '../../services/mockData.js'
import { safeSourceUrl } from '../../services/api.js'

function formatEstimate(amount, min, max) {
  if (min == null || max == null || min === max) return fmtMoney(amount)
  return `${fmtMoney(min)} – ${fmtMoney(max)}`
}

export default function CostProjection({ projection, compact = false }) {
  if (!projection) return null
  const estimatedItems = (projection.items || []).filter(
    (item) => item.category !== 'accommodation' && item.category !== 'transport'
  )
  const subtotalRange = projection.subtotalRangeVnd
  const label = projection.uncovered?.length ? 'Estimated subtotal' : 'Estimated total'
  return (
    <div className="cost-breakdown" aria-label="Cost estimate">
      <p><strong>{label}: {formatEstimate(projection.subtotalVnd, subtotalRange?.min, subtotalRange?.max)}</strong></p>
      <p className="muted">
        Includes known costs and reference estimates for the items shown.
      </p>
      {!compact && estimatedItems.map((item, index) => {
        const sourceUrl = safeSourceUrl(item.sourceUrl)
        return (
          <div className="cost-row" key={`${item.category}-${item.activityId || index}`}>
            <span>{item.name} · estimated {sourceUrl && (
              <a href={sourceUrl} target="_blank" rel="noreferrer" aria-label={`Price source for ${item.name}`}>
                Source
              </a>
            )}</span>
            <span>{formatEstimate(item.amountVnd, item.minVnd, item.maxVnd)}</span>
          </div>
        )
      })}
      {projection.uncovered?.length > 0 && <p className="cost-warning">Not included — missing data: {projection.uncovered.join(', ')}. Missing amounts are not counted as zero.</p>}
      {!compact && projection.assumptions?.length > 0 && <details><summary>Estimate assumptions</summary><ul>{projection.assumptions.map(note => <li key={note}>{note}</li>)}</ul></details>}
    </div>
  )
}
