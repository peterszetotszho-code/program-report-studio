const integerFormatter = new Intl.NumberFormat('en-US');
const decimalFormatter = new Intl.NumberFormat('en-US', { maximumFractionDigits: 2 });

export function formatNumber(value) {
  const number = Number(value);
  return Number.isFinite(number) ? integerFormatter.format(number) : '0';
}

export function formatHours(value) {
  const number = Number(value);
  if (!Number.isFinite(number)) return '0';
  return decimalFormatter.format(Math.round(number * 100) / 100);
}

export function formatDateTime(value) {
  if (!value) return '—';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return String(value);
  const pad = (part) => String(part).padStart(2, '0');
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

export function formatFileSize(bytes) {
  if (!Number.isFinite(bytes)) return '';
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function periodLabel(from, to) {
  if (!from && !to) return '全部期間';
  return `${from || '最早'} 至 ${to || '最新'}`;
}
