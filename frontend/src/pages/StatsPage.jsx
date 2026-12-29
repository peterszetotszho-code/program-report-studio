import { useEffect, useState } from 'react';
import { getStats } from '../api';
import BarChart from '../components/BarChart';
import EmptyState from '../components/EmptyState';
import ErrorBanner from '../components/ErrorBanner';
import PageHeader from '../components/PageHeader';
import LoadingBlock, { Spinner } from '../components/Loading';
import { Icon } from '../components/Icons';
import { formatHours, formatNumber, periodLabel } from '../utils/format';

const EMPTY_FILTERS = { from: '', to: '' };

const STAT_CARDS = [
  { key: 'activities', label: '活動數目', unit: '項', icon: 'list' },
  { key: 'attendee_visits', label: '服務人次', unit: '人次', icon: 'users' },
  { key: 'volunteers', label: '義工人次', unit: '人次', icon: 'heart' },
  { key: 'volunteer_hours', label: '義工時數', unit: '小時', icon: 'clock', hours: true },
];

export default function StatsPage() {
  const [filterForm, setFilterForm] = useState(EMPTY_FILTERS);
  const [query, setQuery] = useState(EMPTY_FILTERS);
  const [stats, setStats] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  // Debounce filter changes into the applied query.
  useEffect(() => {
    const timer = setTimeout(() => {
      setQuery((previous) =>
        previous.from === filterForm.from && previous.to === filterForm.to
          ? previous
          : { ...filterForm },
      );
    }, 300);
    return () => clearTimeout(timer);
  }, [filterForm]);

  useEffect(() => {
    let ignore = false;
    setLoading(true);
    setError('');
    getStats(query)
      .then((data) => {
        if (!ignore) setStats(data);
      })
      .catch((err) => {
        if (!ignore) {
          setError(err.message);
          setStats(null);
        }
      })
      .finally(() => {
        if (!ignore) setLoading(false);
      });
    return () => {
      ignore = true;
    };
  }, [query]);

  function clearFilters() {
    setFilterForm(EMPTY_FILTERS);
    setQuery(EMPTY_FILTERS);
  }

  const totals = stats?.totals || {};
  const byMonth = Array.isArray(stats?.by_month) ? stats.by_month : [];
  const byCategory = Array.isArray(stats?.by_category) ? stats.by_category : [];
  const activePeriod = stats?.period || {
    from: query.from || null,
    to: query.to || null,
  };
  const hasFilter = Boolean(query.from || query.to);

  return (
    <div className="stack">
      <PageHeader
        eyebrow="數據洞察"
        title="統計圖表"
        description="所有統計數字由後端資料庫直接計算，可依日期區間篩選；日期包含首尾兩日，留空代表不限。"
      />

      <section className="card">
        <div className="filters">
          <div className="field">
            <label htmlFor="stats-from">由日期</label>
            <input
              id="stats-from"
              className="input"
              type="date"
              value={filterForm.from}
              onChange={(event) =>
                setFilterForm((previous) => ({
                  ...previous,
                  from: event.target.value,
                }))
              }
            />
          </div>
          <div className="field">
            <label htmlFor="stats-to">至日期</label>
            <input
              id="stats-to"
              className="input"
              type="date"
              value={filterForm.to}
              onChange={(event) =>
                setFilterForm((previous) => ({
                  ...previous,
                  to: event.target.value,
                }))
              }
            />
          </div>
          <div className="filter-actions">
            <button
              type="button"
              className="btn btn-ghost"
              onClick={clearFilters}
              disabled={!filterForm.from && !filterForm.to && !hasFilter}
            >
              清除篩選
            </button>
          </div>
        </div>
        <p className="field-hint filter-hint">變更篩選條件後會自動重新計算。</p>
      </section>

      {error && <ErrorBanner message={error} onDismiss={() => setError('')} />}

      <div className={`stack${loading ? ' is-refreshing' : ''}`}>
        <div className="stat-grid" aria-live="polite">
          {STAT_CARDS.map((card) => {
            const raw = totals[card.key];
            const value =
              stats && raw !== undefined && raw !== null
                ? card.hours
                  ? formatHours(raw)
                  : formatNumber(raw)
                : '—';
            return (
              <div className="stat-card" key={card.key}>
                <div className="stat-top">
                  <span className="stat-icon">
                    <Icon name={card.icon} size={18} />
                  </span>
                  <span className="stat-label">{card.label}</span>
                </div>
                <div className="stat-value">
                  {value}
                  <span className="stat-unit">{card.unit}</span>
                </div>
              </div>
            );
          })}
        </div>

        <section className="card">
          <div className="card-head">
            <div>
              <h2 className="card-title">每月服務人次</h2>
              <p className="card-sub">
                統計期間：{periodLabel(activePeriod.from, activePeriod.to)}
                {loading && (
                  <span className="inline-loading">
                    <Spinner />
                    更新中…
                  </span>
                )}
              </p>
            </div>
          </div>

          {!stats && loading ? (
            <LoadingBlock label="載入統計資料中…" />
          ) : byMonth.length > 0 ? (
            <BarChart data={byMonth} />
          ) : (
            <EmptyState
              icon="chart"
              title={error ? '暫時無法顯示圖表' : '此期間沒有統計資料'}
              description={
                error
                  ? '請確認後端服務正常運作，或調整篩選條件後再試。'
                  : hasFilter
                    ? '試試調整或清除日期篩選條件。'
                    : '先到「匯入資料」或「活動記錄」新增活動，圖表便會顯示每月服務人次。'
              }
            />
          )}
          {byMonth.length > 0 && (
            <p className="field-hint chart-hint">
              長條高度代表每月服務人次（參加人數的總和），數值標示於長條上方。
            </p>
          )}
        </section>

        <div className="stats-tables">
          <section className="card">
            <div className="card-head">
              <div>
                <h2 className="card-title">按類別統計</h2>
                <p className="card-sub">各服務類別的活動數目、服務人次及義工時數。</p>
              </div>
            </div>
            <div className="table-wrap">
              <table className="data data-compact">
                <caption className="visually-hidden">按類別統計表</caption>
                <thead>
                  <tr>
                    <th>類別</th>
                    <th className="num">活動數目</th>
                    <th className="num">服務人次</th>
                    <th className="num">義工時數</th>
                  </tr>
                </thead>
                <tbody>
                  {byCategory.length === 0 ? (
                    <tr>
                      <td colSpan={4} className="table-empty">
                        {loading ? '載入中…' : '此期間沒有類別資料'}
                      </td>
                    </tr>
                  ) : (
                    byCategory.map((row) => (
                      <tr key={row.category}>
                        <td>
                          <span className="badge badge-neutral">{row.category}</span>
                        </td>
                        <td className="num">{formatNumber(row.activities)}</td>
                        <td className="num">{formatNumber(row.attendee_visits)}</td>
                        <td className="num">{formatHours(row.volunteer_hours)}</td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </section>

          <section className="card">
            <div className="card-head">
              <div>
                <h2 className="card-title">按月份統計</h2>
                <p className="card-sub">各月份的活動數目、服務人次及義工時數。</p>
              </div>
            </div>
            <div className="table-wrap">
              <table className="data data-compact">
                <caption className="visually-hidden">按月份統計表</caption>
                <thead>
                  <tr>
                    <th>月份</th>
                    <th className="num">活動數目</th>
                    <th className="num">服務人次</th>
                    <th className="num">義工時數</th>
                  </tr>
                </thead>
                <tbody>
                  {byMonth.length === 0 ? (
                    <tr>
                      <td colSpan={4} className="table-empty">
                        {loading ? '載入中…' : '此期間沒有月份資料'}
                      </td>
                    </tr>
                  ) : (
                    byMonth.map((row) => (
                      <tr key={row.month}>
                        <td className="nowrap">{row.month}</td>
                        <td className="num">{formatNumber(row.activities)}</td>
                        <td className="num">{formatNumber(row.attendee_visits)}</td>
                        <td className="num">{formatHours(row.volunteer_hours)}</td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </section>
        </div>
      </div>
    </div>
  );
}
