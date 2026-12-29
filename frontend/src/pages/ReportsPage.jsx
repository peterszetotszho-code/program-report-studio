import { useCallback, useEffect, useState } from 'react';
import { generateReport, getHealth, getReports } from '../api';
import ErrorBanner from '../components/ErrorBanner';
import EmptyState from '../components/EmptyState';
import PageHeader from '../components/PageHeader';
import LoadingBlock, { Spinner } from '../components/Loading';
import StatusBadge from '../components/StatusBadge';
import { Icon } from '../components/Icons';
import { formatDateTime, periodLabel } from '../utils/format';
import ReportDetail from './ReportDetail';

const EMPTY_FORM = { from: '', to: '', title: '' };

function modeLabel(health) {
  if (!health) return '';
  if (health.llm === 'deepseek') return 'DeepSeek API';
  if (health.llm === 'custom') return '自訂 LLM';
  return '範本模式（demo）';
}

export default function ReportsPage({ reportId, navigate }) {
  const [health, setHealth] = useState(null);
  const [healthError, setHealthError] = useState('');

  const [form, setForm] = useState(EMPTY_FORM);
  const [generating, setGenerating] = useState(false);
  const [formError, setFormError] = useState('');

  const [reports, setReports] = useState([]);
  const [listLoading, setListLoading] = useState(true);
  const [listError, setListError] = useState('');

  const loadReports = useCallback(async ({ silent = false } = {}) => {
    if (!silent) setListLoading(true);
    setListError('');
    try {
      const data = await getReports();
      setReports(Array.isArray(data) ? data : []);
    } catch (err) {
      setListError(err.message);
    } finally {
      if (!silent) setListLoading(false);
    }
  }, []);

  useEffect(() => {
    loadReports();
  }, [loadReports]);

  useEffect(() => {
    let ignore = false;
    getHealth()
      .then((data) => {
        if (!ignore) {
          setHealth(data);
          setHealthError('');
        }
      })
      .catch((err) => {
        if (!ignore) setHealthError(err.message);
      });
    return () => {
      ignore = true;
    };
  }, []);

  async function handleGenerate(event) {
    event.preventDefault();
    setFormError('');
    const from = form.from;
    const to = form.to;
    const title = form.title.trim();

    if (!from || !to) {
      setFormError('請選擇報告期間的開始及結束日期');
      return;
    }
    if (from > to) {
      setFormError('開始日期不可晚於結束日期');
      return;
    }

    setGenerating(true);
    try {
      const created = await generateReport({ from, to, title });
      setForm((previous) => ({ ...previous, title: '' }));
      loadReports({ silent: true });
      navigate(`reports/${created.id}`);
    } catch (err) {
      setFormError(err.message);
    } finally {
      setGenerating(false);
    }
  }

  if (reportId) {
    return (
      <ReportDetail
        reportId={reportId}
        onChanged={() => loadReports({ silent: true })}
      />
    );
  }

  return (
    <div className="stack">
      <PageHeader
        eyebrow="報告工作台"
        title="服務報告"
        description="選擇報告期間生成初稿，檢視數字檢查結果、修改文字、由人手指令批准，然後匯出 Word。"
      />

      <section className="card">
        <div className="card-head">
          <div>
            <h2 className="card-title">生成新報告</h2>
            <p className="card-sub">
              系統會擷取所選期間的活動記錄與統計數據，由 AI 撰寫報告文字；報告內的數字並非由 AI 自行計算。
            </p>
          </div>
        </div>

        {formError && (
          <ErrorBanner message={formError} onDismiss={() => setFormError('')} />
        )}

        <form className="report-form" onSubmit={handleGenerate} noValidate>
          <div className="field">
            <label htmlFor="report-from">開始日期</label>
            <input
              id="report-from"
              className="input"
              type="date"
              value={form.from}
              onChange={(event) =>
                setForm((previous) => ({ ...previous, from: event.target.value }))
              }
              disabled={generating}
            />
          </div>
          <div className="field">
            <label htmlFor="report-to">結束日期</label>
            <input
              id="report-to"
              className="input"
              type="date"
              value={form.to}
              onChange={(event) =>
                setForm((previous) => ({ ...previous, to: event.target.value }))
              }
              disabled={generating}
            />
          </div>
          <div className="field">
            <label htmlFor="report-title">報告標題（選填）</label>
            <input
              id="report-title"
              className="input"
              type="text"
              value={form.title}
              onChange={(event) =>
                setForm((previous) => ({ ...previous, title: event.target.value }))
              }
              placeholder="留空則自動命名為「開始日期 至 結束日期 服務報告」"
              maxLength={160}
              disabled={generating}
            />
          </div>
          <button
            type="submit"
            className="btn btn-primary report-generate-btn"
            disabled={generating}
          >
            {generating ? (
              <>
                <Spinner />
                生成中…
              </>
            ) : (
              <>
                <Icon name="document" size={16} />
                生成報告
              </>
            )}
          </button>
        </form>

        {generating && (
          <p className="field-hint generating-hint">
            正在生成報告，AI 模式可能需要數十秒，請稍候…
          </p>
        )}

        <div className="mode-note">
          <span className="mode-icon">
            <Icon name="shield" size={18} />
          </span>
          <div className="mode-body">
            <span className="mode-title">未設定 API key 時使用範本模式</span>
            {health && (
              <span
                className={`badge ${
                  health.demo_mode ? 'badge-draft' : 'badge-neutral'
                }`}
              >
                目前後端模式：{modeLabel(health)}
              </span>
            )}
            {!health && !healthError && (
              <span className="mode-pending">正在讀取後端模式…</span>
            )}
            {healthError && (
              <span className="mode-error">無法取得後端模式：{healthError}</span>
            )}
          </div>
        </div>
      </section>

      <section className="card">
        <div className="card-head">
          <div>
            <h2 className="card-title">報告列表</h2>
            <p className="card-sub">
              按建立時間由新至舊排列；點擊報告可檢視內容、修改草稿、批准及匯出。
            </p>
          </div>
          <button
            type="button"
            className="btn btn-ghost btn-sm"
            onClick={() => loadReports()}
            disabled={listLoading}
          >
            <Icon name="refresh" size={15} />
            重新整理
          </button>
        </div>

        {listError && (
          <ErrorBanner message={listError} onDismiss={() => setListError('')} />
        )}

        {listLoading && reports.length === 0 ? (
          <LoadingBlock label="載入報告列表中…" />
        ) : reports.length === 0 ? (
          listError ? null : (
            <EmptyState
              icon="document"
              title="尚未生成任何報告"
              description="在上方選擇報告期間，然後按「生成報告」建立第一份服務報告。"
            />
          )
        ) : (
          <div className="report-list">
            {reports.map((report) => {
              const mismatchCount = Array.isArray(report.checks?.mismatches)
                ? report.checks.mismatches.length
                : 0;
              return (
                <a
                  key={report.id}
                  className="report-row"
                  href={`#/reports/${report.id}`}
                >
                  <div className="report-row-main">
                    <p className="report-row-title">{report.title}</p>
                    <div className="report-row-meta">
                      <span>
                        <Icon name="calendar" size={13} />
                        {periodLabel(report.period_start, report.period_end)}
                      </span>
                      <span>版本 v{report.version}</span>
                      <span>更新於 {formatDateTime(report.updated_at)}</span>
                      {report.checks && !report.checks.passed && (
                        <span className="text-danger">
                          數字檢查：{mismatchCount} 項不符
                        </span>
                      )}
                    </div>
                  </div>
                  <div className="report-row-side">
                    <StatusBadge status={report.status} />
                    <span className="report-row-arrow" aria-hidden="true">
                      <Icon name="arrowRight" size={16} />
                    </span>
                  </div>
                </a>
              );
            })}
          </div>
        )}
      </section>
    </div>
  );
}
