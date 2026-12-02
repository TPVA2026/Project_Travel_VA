export default function Loading({ message = 'Loading...', size = 'normal', variant = 'spinner' }) {
  const sizeClass = size === 'small' ? 'loading-sm' : size === 'large' ? 'loading-lg' : ''

  return (
    <div
      role="status"
      aria-live="polite"
      className={`loading-container ${sizeClass}`}
    >
      {variant === 'plane' ? (
        <img className="loading-plane" src="/assets/plane-loader.svg" alt="" width="112" height="112" />
      ) : (
        <div className="loading-spinner" aria-hidden="true" />
      )}
      <span className="loading-text">{message}</span>
    </div>
  )
}
