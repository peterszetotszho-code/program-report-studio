export function Spinner() {
  return <span className="spinner" aria-hidden="true" />;
}

export default function LoadingBlock({ label = '載入中…' }) {
  return (
    <div className="loading-block" role="status" aria-live="polite">
      <span className="spinner" aria-hidden="true" />
      <span>{label}</span>
    </div>
  );
}
