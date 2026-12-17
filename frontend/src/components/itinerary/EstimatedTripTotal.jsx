import { Link } from 'react-router-dom'
import { FREE_LABEL, fmtMoney, roundVnd100k } from '../../utils/money.js'
import { formatMissingCostList } from '../../services/tripEstimate.js'
import Icon from '../common/Icon.jsx'

const SOURCE_BADGE = {
  known: { label: 'Known', className: 'cost-status--known' },
  estimate: { label: 'Estimated', className: 'cost-status--unverified' },
  missing: { label: 'No data', className: 'cost-status--no-data' },
}

function Amount({ value, emptyLabel = 'Not enough data' }) {
  if (value == null) return <span className="estimate-missing">{emptyLabel}</span>
  return <span>{fmtMoney(value)}</span>
}

function SourceBadge({ source }) {
  const badge = SOURCE_BADGE[source]
  if (!badge) return null
  return <span className={`cost-status ${badge.className}`}>{badge.label}</span>
}

function Row({ label, value, emptyLabel, source, emphasis = false }) {
  return (
    <div className={`estimate-row${emphasis ? ' estimate-row--emphasis' : ''}`}>
      <span className="estimate-row-label">
        {label}
        <SourceBadge source={source} />
      </span>
      {typeof value === 'string' ? (
        <strong>{value}</strong>
      ) : (
        <strong>
          <Amount value={value} emptyLabel={emptyLabel} />
        </strong>
      )}
    </div>
  )
}

export default function EstimatedTripTotal({ estimate, dayCount, resolveName }) {
  const total = estimate?.estimatedTotal
  const known = estimate?.knownTotal
  const complete = Boolean(estimate?.complete)
  const missing = formatMissingCostList(estimate?.missingCombined, resolveName)
  const shownMissing = missing.slice(0, 4)
  const extraMissing = missing.length - shownMissing.length

  const meta = []
  if (estimate?.travelers != null) {
    meta.push(`${estimate.travelers} ${estimate.travelers === 1 ? 'traveler' : 'travelers'}`)
  }
  if (dayCount > 0) meta.push(`${dayCount} ${dayCount === 1 ? 'day' : 'days'}`)

  const activityItems = Array.isArray(estimate?.projection?.items)
    ? estimate.projection.items.filter(
        (item) => item?.category === 'activities' || item?.category === 'activity'
      )
    : []
  const activitiesAmount =
    activityItems.length > 0 &&
    activityItems.every((item) => item?.amountVnd != null && Number.isFinite(Number(item.amountVnd)))
      ? activityItems.reduce((acc, item) => acc + Number(item.amountVnd), 0)
      : null

  const categoryValues = [
    estimate?.stay,
    estimate?.transport,
    estimate?.dining,
    activitiesAmount,
  ].filter((val) => val != null && Number.isFinite(Number(val)))
  const unroundedCategorySum = categoryValues.reduce((acc, val) => acc + Number(val), 0)
  const roundedCategorySum = categoryValues.reduce(
    (acc, val) => acc + roundVnd100k(Number(val)),
    0
  )
  const displayedTotal =
    total == null
      ? null
      : categoryValues.length > 0 && Math.abs(unroundedCategorySum - Number(total)) <= 1
        ? roundedCategorySum
        : roundVnd100k(total)
  const displayedKnown =
    known != null &&
    categoryValues.length > 0 &&
    Math.abs(unroundedCategorySum - Number(known)) <= 1
      ? roundedCategorySum
      : known

  return (
    <section className="trip-estimate selected-wide" aria-labelledby="trip-estimate-title">
      <div className="trip-estimate-total">
        <p className="trip-estimate-kicker">
          <Icon name="wallet" size={15} />
          Planning estimate
          <span className={`estimate-status ${complete ? 'is-complete' : 'is-partial'}`}>
            {complete ? 'Complete' : 'Needs review · Partial'}
          </span>
        </p>
        <h2 id="trip-estimate-title">Estimated trip total</h2>
        {displayedTotal != null ? (
          <p className="trip-estimate-amount">
            {displayedTotal === 0 ? FREE_LABEL : displayedTotal.toLocaleString('en-US')}
            {displayedTotal !== 0 && <small>VND</small>}
          </p>
        ) : (
          <p className="trip-estimate-amount trip-estimate-amount--partial">
            Partial estimate
          </p>
        )}
        {estimate?.minimumEstimate && (
          <p className="trip-estimate-meta trip-estimate-minimum">
            Minimum estimate (cheapest fare, “from” room price)
            {estimate.uncounted?.length > 0 ? ` · not included: ${estimate.uncounted.join(', ')}` : ''}
          </p>
        )}
        {total == null && displayedKnown != null && (
          <p className="trip-estimate-meta">
            Known so far: {fmtMoney(displayedKnown)} — excluded items are not counted as zero.
          </p>
        )}
        {meta.length > 0 && <p className="trip-estimate-meta">For {meta.join(' · ')}</p>}
        <p className="trip-estimate-note">
          Known costs and clearly labelled estimates are added together. This is a planning
          estimate, not a confirmed price.
        </p>
      </div>

      <div className="trip-estimate-breakdown">
        <h3>What’s in the estimate</h3>
        <div className="estimate-rows">
          <Row label="Stay" value={estimate?.stay} source={estimate?.staySource} />
          <Row label="Transport" value={estimate?.transport} source={estimate?.transportSource} />
          <Row
            label={estimate?.diningLabel || 'Dining'}
            value={estimate?.dining}
            source={estimate?.diningSource}
          />
          {activitiesAmount != null && (
            <Row
              label="Activities & tickets"
              value={activitiesAmount}
              source="estimate"
            />
          )}
          <Row
            label={estimate?.knownLabel || 'Known costs · partial'}
            value={displayedKnown}
            source="known"
            emptyLabel="Not available"
            emphasis
          />
          <Row
            label="Your budget"
            value={estimate?.budget != null ? estimate.budget : 'Not set'}
          />
        </div>

        {estimate?.budgetWarning && (
          <p className="estimate-caveat" data-testid="budget-warning">
            <Icon name="alert" size={14} />
            <span>{estimate.budgetWarning}</span>
          </p>
        )}

        <p className="estimate-rounding-note">
          Amounts are rounded to the nearest 100,000 VND (≥ 50,000 rounds up; &lt; 50,000 rounds down).
        </p>

        <p className="estimate-legend">
          <span className="cost-status cost-status--known">Known</span>
          <span>confirmed from sources</span>
          <span className="cost-status cost-status--unverified">Estimated</span>
          <span>from source ranges</span>
          <span className="cost-status cost-status--no-data">No data</span>
          <span>not counted as zero</span>
        </p>

        {!complete && (
          <p className="estimate-caveat">
            <Icon name="alert" size={14} />
            <span>
              Partial estimate — some costs are not included yet.
              {shownMissing.length > 0 && (
                <>
                  {' '}Missing: {shownMissing.join(', ')}
                  {extraMissing > 0 ? ` and ${extraMissing} more` : ''}.
                </>
              )}{' '}
              Missing amounts are never treated as zero.{' '}
              <Link to="/" className="estimate-caveat-action">
                Adjust trip details
              </Link>
            </span>
          </p>
        )}
      </div>
    </section>
  )
}
