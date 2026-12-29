import { formatNumber } from '../utils/format';

// Monthly attendee-visit bar chart built with plain CSS (no chart library).
export default function BarChart({ data }) {
  if (!data || data.length === 0) return null;

  const values = data.map((row) => Math.max(0, Number(row.attendee_visits) || 0));
  const max = Math.max(...values, 1);

  return (
    <div className="chart" role="img" aria-label="每月服務人次長條圖">
      <div className="chart-bars">
        {data.map((row, index) => {
          const value = values[index];
          const heightPercent = value > 0 ? Math.max((value / max) * 100, 3) : 0;
          return (
            <div
              className="chart-col"
              key={row.month}
              title={`${row.month}：${formatNumber(value)} 服務人次`}
            >
              <span className="chart-value">{formatNumber(value)}</span>
              <div className="chart-track">
                {value > 0 ? (
                  <div className="chart-bar" style={{ height: `${heightPercent}%` }} />
                ) : (
                  <div className="chart-bar chart-bar-zero" />
                )}
              </div>
              <span className="chart-label">{row.month}</span>
            </div>
          );
        })}
      </div>
    </div>
  );
}
