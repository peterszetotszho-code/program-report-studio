import { Icon } from './Icons';

export default function ErrorBanner({ message, onDismiss, tone = 'error' }) {
  if (!message) return null;
  const icon = tone === 'success' ? 'check' : 'alert';
  return (
    <div
      className={`banner banner-${tone}`}
      role={tone === 'error' ? 'alert' : 'status'}
    >
      <Icon name={icon} size={18} />
      <div className="banner-body">{message}</div>
      {onDismiss && (
        <button
          type="button"
          className="banner-close"
          onClick={onDismiss}
          aria-label="關閉提示"
        >
          <Icon name="close" size={15} />
        </button>
      )}
    </div>
  );
}
