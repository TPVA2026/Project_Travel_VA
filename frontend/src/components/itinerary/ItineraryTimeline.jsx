import ActivityCard from './ActivityCard.jsx'
import Icon from '../common/Icon.jsx'
import { buildStopKey } from '../../services/itineraryEdit.js'

function formatDate(value) {
  if (!value) return null
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return date.toLocaleDateString('en-GB', {
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
  })
}

export default function ItineraryTimeline({
  days,
  placesById,
  activitySources,
  destinationLabel,
  destinationId,
  diningEstimateByKey,
  activeStopKey = null,
  showPriceStatus = true,
  onHoverStop,
  onFocusMapStop,
  onEditStop,
}) {
  if (!days || days.length === 0) {
    return (
      <div className="empty-timeline-box">
        <p className="muted">No schedule details yet.</p>
      </div>
    )
  }

  return (
    <div className="timeline-container">
      <div className="timeline">
        {days.map((d) => {
          const dayNumber = d.day || d.dayNumber
          const activities = d.activities || []
          const attractionsCount = activities.filter(
            (a) => a.type === 'sightseeing' || a.type === 'attraction'
          ).length
          const diningCount = activities.filter(
            (a) => a.type === 'dining' || a.type === 'meal'
          ).length
          const dateLabel = formatDate(d.date)

          return (
            <div
              key={dayNumber}
              className="timeline-day-group"
              id={`trip-day-${dayNumber}`}
              data-day-number={dayNumber}
            >
              <div className="timeline-node" aria-hidden="true" />

              <div className="timeline-day-header">
                <div className="tl-day-wrap">
                  <span className="tl-day">Day {dayNumber}</span>
                  {dateLabel && (
                    <>
                      <span className="tl-date-separator" aria-hidden="true">—</span>
                      <span className="tl-date">{dateLabel}</span>
                    </>
                  )}
                </div>

                <div className="tl-summary">
                  {attractionsCount > 0 && (
                    <span
                      className="tl-badge tl-badge-attraction"
                      title={`${attractionsCount} sightseeing stops`}
                    >
                      <Icon name="landmark" size={14} />
                      {attractionsCount}
                    </span>
                  )}
                  {diningCount > 0 && (
                    <span
                      className="tl-badge tl-badge-dining"
                      title={`${diningCount} dining stops`}
                    >
                      <Icon name="utensils" size={14} />
                      {diningCount}
                    </span>
                  )}
                </div>
              </div>

              <div className="timeline-activities">
                {activities.length === 0 ? (
                  <p className="muted small">No activities for this day.</p>
                ) : (
                  activities.map((act, idx) => {
                    const leg =
                      d.travelLegs?.[idx - 1] ||
                      (act.travelMin != null ? { durationMin: act.travelMin } : null)

                    const place =
                      placesById?.get?.(String(act.placeId)) ||
                      placesById?.[act.placeId] ||
                      null
                    const placeSource = place?.sourceUrl
                      ? { url: place.sourceUrl, label: place.source }
                      : null
                    const source =
                      placeSource || activitySources?.get?.(String(act.activityId)) || null

                    const prevAct = idx > 0 ? activities[idx - 1] : null
                    const prevEndTime = prevAct?.end || prevAct?.endTime || null
                    const stopIndex = idx + 1
                    const stopKey = buildStopKey(dayNumber, stopIndex)
                    const diningEstimateKey = String(act.activityId || stopKey)

                    return (
                      <ActivityCard
                        key={stopKey}
                        activity={act}
                        place={place}
                        travelLeg={idx > 0 ? leg : null}
                        prevEndTime={prevEndTime}
                        showConnector={idx > 0}
                        destinationLabel={destinationLabel}
                        destinationId={destinationId}
                        source={source}
                        dayNumber={dayNumber}
                        stopIndex={stopIndex}
                        stopKey={stopKey}
                        isHighlighted={Boolean(activeStopKey && stopKey === activeStopKey)}
                        diningEstimate={diningEstimateByKey?.get?.(diningEstimateKey) || null}
                        showPriceStatus={showPriceStatus}
                        onHoverStop={onHoverStop}
                        onFocusMapStop={onFocusMapStop}
                        onEditStop={
                          onEditStop
                            ? (activity) => onEditStop(dayNumber, activity, stopIndex)
                            : undefined
                        }
                      />
                    )
                  })
                )}
              </div>
            </div>
          )
        })}
      </div>
    </div>
  )
}
