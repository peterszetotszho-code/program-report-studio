import { useCallback, useEffect, useState } from 'react';
import {
  approveReport,
  getAuditLog,
  getReport,
  updateReport,
} from '../api';
import ErrorBanner from '../components/ErrorBanner';
import PageHeader from '../components/PageHeader';
import LoadingBlock, { Spinner } from '../components/Loading';
import StatusBadge from '../components/StatusBadge';
import { Icon } from '../components/Icons';
import { formatDateTime, periodLabel } from '../utils/format';

const ACTION_LABELS = {
  'import.created': '匯入資料',
  'activity.created': '新增活動',
  'activity.updated': '更新活動',
  'activity.deleted': '刪除活動',
  'report.generated': '生成報告',
  'report.edited': '儲存草稿',
  'report.approved': '批准報告',
  'report.exported': '匯出 Word',
};

function cloneSections(sections) {
  return (Array.isArray(sections) ? sections : []).map((section) => ({
    heading: section.heading || '',
    paragraphs: Array.isArray(section.paragraphs) ? [...section.paragraphs] : [],
  }));
}

function describeDetail(detail) {
  if (!detail) return '';
  if (typeof detail === 'string') return detail;
  if (typeof detail !== 'object') return String(detail);
  return Object.entries(detail)
    .map(([key, value]) => {
      const text =
        value !== null && typeof value === 'object'
          ? JSON.stringify(value)
          : String(value ?? '—');
      return `${key}：${text.length > 80 ? `${text.slice(0, 80)}…` : text}`;
    })
    .join('・');
}

export default function ReportDetail({ reportId, onChanged }) {
  const [report, setReport] = useState(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');

  const [title, setTitle] = useState('');
  const [sections, setSections] = useState([]);
  const [dirty, setDirty] = useState(false);
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState('');
  const [notice, setNotice] = useState('');

  const [approver, setApprover] = useState('');
  const [approving, setApproving] = useState(false);
  const [approveError, setApproveError] = useState('');

  const [audit, setAudit] = useState([]);
  const [auditLoading, setAuditLoading] = useState(true);
  const [auditError, setAuditError] = useState('');

  const applyReport = useCallback((data) => {
    setReport(data);
    setTitle(data.title || '');
    setSections(cloneSections(data.content?.sections));
    setDirty(false);
  }, []);

  const loadReport = useCallback(async () => {
    setLoading(true);
    setLoadError('');
    try {
      const data = await getReport(reportId);
      applyReport(data);
    } catch (err) {
      setLoadError(err.message);
      setReport(null);
    } finally {
      setLoading(false);
    }
  }, [reportId, applyReport]);

  const loadAudit = useCallback(async () => {
    setAuditLoading(true);
    setAuditError('');
    try {
      const data = await getAuditLog({ reportId });
      setAudit(Array.isArray(data) ? data : []);
    } catch (err) {
      setAuditError(err.message);
    } finally {
      setAuditLoading(false);
    }
  }, [reportId]);

  useEffect(() => {
    setReport(null);
    setTitle('');
    setSections([]);
    setDirty(false);
    setSaveError('');
    setNotice('');
    setApprover('');
    setApproveError('');
    setAudit([]);
    loadReport();
    loadAudit();
  }, [loadReport, loadAudit]);

  const isDraft = report?.status === 'draft';
  const checks = report?.checks || { passed: false, mismatches: [] };
  const mismatches = Array.isArray(checks.mismatches) ? checks.mismatches : [];
  const busy = saving || approving;

  function handleTitleChange(value) {
    setTitle(value);
    setDirty(true);
    setNotice('');
  }

  function handleParagraphChange(sectionIndex, paragraphIndex, value) {
    setSections((previous) =>
      previous.map((section, si) =>
        si !== sectionIndex
          ? section
          : {
              ...section,
              paragraphs: section.paragraphs.map((paragraph, pi) =>
                pi === paragraphIndex ? value : paragraph,
              ),
            },
      ),
    );
    setDirty(true);
    setNotice('');
  }

  function focusParagraph(sectionIndex, paragraphIndex) {
    const element = document.getElementById(`para-${sectionIndex}-${paragraphIndex}`);
    if (element) {
      element.scrollIntoView({ behavior: 'smooth', block: 'center' });
      element.focus({ preventScroll: true });
    }
  }

  // PUT the draft and return the updated report, or null when validation/API fails.
  async function persistDraft() {
    if (!title.trim()) {
      setSaveError('請填寫報告標題');
      return null;
    }
    for (let si = 0; si < sections.length; si += 1) {
      const heading = sections[si].heading || `第 ${si + 1} 節`;
      if (
        sections[si].paragraphs.length === 0 ||
        sections[si].paragraphs.some((paragraph) => !String(paragraph || '').trim())
      ) {
        setSaveError(`「${heading}」有空白段落，請填寫內容後再儲存。`);
        return null;
      }
    }

    setSaving(true);
    setSaveError('');
    setNotice('');
    try {
      const updated = await updateReport(reportId, {
        title: title.trim(),
        content: {
          sections,
          cited_record_ids: report?.content?.cited_record_ids || [],
        },
      });
      applyReport(updated);
      return updated;
    } catch (err) {
      setSaveError(err.message);
      return null;
    } finally {
      setSaving(false);
    }
  }

  async function handleSave() {
    const updated = await persistDraft();
    if (updated) {
      setNotice('草稿已儲存，數字檢查已更新。');
      onChanged?.();
    }
  }

  async function handleApprove() {
    if (!report || report.status !== 'draft') return;
    setApproveError('');
    const name = approver.trim();
    if (!name) {
      setApproveError('請先輸入批准人姓名');
      return;
    }
    if (!report.checks?.passed) {
      setApproveError('報告仍有數字與統計不符，請先修正');
      return;
    }

    setApproving(true);
    try {
      let current = report;
      if (dirty) {
        // Contract: save first (PUT) before approving.
        const saved = await persistDraft();
        if (!saved) {
          setApproveError('草稿儲存失敗，未能批准；請先處理儲存錯誤。');
          return;
        }
        current = saved;
        if (!saved.checks?.passed) {
          setApproveError('儲存後數字檢查未通過，請先修正標示的段落再批准。');
          return;
        }
      }

      const updated = await approveReport(current.id, name);
      applyReport(updated);
      setNotice('報告已批准，現在可以匯出 Word。');
      onChanged?.();
      await loadAudit();
    } catch (err) {
      setApproveError(err.message);
    } finally {
      setApproving(false);
    }
  }

  function handleExportClick() {
    // Export is logged server-side; refresh the audit trail shortly after.
    window.setTimeout(() => {
      loadAudit();
    }, 1500);
  }

  const backLink = (
    <a href="#/reports" className="back-link">
      <Icon name="arrowLeft" size={16} />
      返回報告列表
    </a>
  );

  if (loading && !report) {
    return (
      <div className="stack">
        <div className="detail-topbar">{backLink}</div>
        <LoadingBlock label="載入報告中…" />
      </div>
    );
  }

  if (loadError && !report) {
    return (
      <div className="stack">
        <div className="detail-topbar">{backLink}</div>
        <ErrorBanner message={loadError} />
        <div>
          <button type="button" className="btn btn-ghost" onClick={loadReport}>
            <Icon name="refresh" size={15} />
            重試
          </button>
        </div>
      </div>
    );
  }

  if (!report) return null;

  return (
    <div className="stack">
      <div className="detail-topbar">
        {backLink}
        <div className="detail-topbar-meta">
          <StatusBadge status={report.status} />
          <span className="muted-text">版本 v{report.version}</span>
        </div>
      </div>

      <PageHeader
        eyebrow="服務報告"
        title="報告詳情"
        description={`報告期間：${periodLabel(report.period_start, report.period_end)}・建立於 ${formatDateTime(report.created_at)}・最近更新 ${formatDateTime(report.updated_at)}`}
      />

      {loadError && <ErrorBanner message={loadError} onDismiss={() => setLoadError('')} />}
      {notice && (
        <ErrorBanner tone="success" message={notice} onDismiss={() => setNotice('')} />
      )}

      <div className="detail-grid">
        <div className="detail-main">
          <section className="card">
            <div className="card-head">
              <div>
                <h2 className="card-title">報告內容</h2>
                <p className="card-sub">
                  {isDraft
                    ? '可直接修改標題及段落內容；儲存草稿後系統會重新執行數字檢查。'
                    : '報告已批准，內容不可再修改。'}
                </p>
              </div>
              {!isDraft && <span className="badge badge-success">已批准</span>}
            </div>

            <div className="field">
              <label htmlFor="report-edit-title">報告標題</label>
              <input
                id="report-edit-title"
                className="input report-title-input"
                type="text"
                value={title}
                onChange={(event) => handleTitleChange(event.target.value)}
                disabled={!isDraft || busy}
                maxLength={160}
              />
            </div>

            <div className="report-sections">
              {sections.map((section, si) => (
                <div className="section-block" key={`${si}-${section.heading}`}>
                  <h3 className="section-heading">
                    <span className="section-index">
                      {String(si + 1).padStart(2, '0')}
                    </span>
                    {section.heading || `第 ${si + 1} 節`}
                  </h3>
                  {section.paragraphs.map((paragraph, pi) => (
                    <div className="para-field" key={pi}>
                      <label className="para-label" htmlFor={`para-${si}-${pi}`}>
                        第 {pi + 1} 段
                      </label>
                      <textarea
                        id={`para-${si}-${pi}`}
                        className="input para-input"
                        rows={Math.max(
                          3,
                          Math.min(10, Math.ceil((String(paragraph).length || 0) / 46)),
                        )}
                        value={paragraph}
                        onChange={(event) =>
                          handleParagraphChange(si, pi, event.target.value)
                        }
                        disabled={!isDraft || busy}
                      />
                    </div>
                  ))}
                </div>
              ))}
            </div>

            {saveError && (
              <div className="detail-error">
                <ErrorBanner message={saveError} onDismiss={() => setSaveError('')} />
              </div>
            )}

            {isDraft && (
              <div className="detail-actions">
                <span className={`detail-actions-hint${dirty ? ' is-dirty' : ''}`}>
                  {dirty ? '有未儲存的修改' : '所有修改已儲存'}
                </span>
                <button
                  type="button"
                  className="btn btn-primary"
                  onClick={handleSave}
                  disabled={busy || !dirty}
                >
                  {saving ? (
                    <>
                      <Spinner />
                      儲存中…
                    </>
                  ) : (
                    <>
                      <Icon name="check" size={16} />
                      儲存草稿
                    </>
                  )}
                </button>
              </div>
            )}
          </section>
        </div>

        <aside className="detail-side">
          <section className="card">
            <div className="card-head">
              <div>
                <h2 className="card-title">數字檢查</h2>
                <p className="card-sub">
                  報告中每個阿拉伯數字都會與生成時的統計快照核對。
                </p>
              </div>
            </div>

            {checks.passed ? (
              <div className="check-pass">
                <Icon name="shield" size={20} />
                <span>數字檢查通過</span>
              </div>
            ) : (
              <div className="check-fail">
                <p className="check-fail-title">
                  <Icon name="alert" size={18} />
                  <span>發現 {mismatches.length} 項數字不符</span>
                </p>
                <ul className="mismatch-list">
                  {mismatches.map((mismatch, index) => {
                    const heading =
                      sections[mismatch.section_index]?.heading ||
                      `第 ${(mismatch.section_index ?? 0) + 1} 節`;
                    return (
                      <li
                        key={`${mismatch.section_index}-${mismatch.paragraph_index}-${mismatch.number}-${index}`}
                      >
                        <button
                          type="button"
                          className="mismatch-btn"
                          onClick={() =>
                            focusParagraph(
                              mismatch.section_index,
                              mismatch.paragraph_index,
                            )
                          }
                          title="點擊前往對應段落"
                        >
                          <span className="mismatch-where">
                            {heading}・第 {(mismatch.paragraph_index ?? 0) + 1} 段
                          </span>
                          <span className="mismatch-msg">{mismatch.message}</span>
                        </button>
                      </li>
                    );
                  })}
                </ul>
                <p className="field-hint check-fail-hint">
                  請修正上述段落的數字，儲存草稿後會重新檢查。
                </p>
              </div>
            )}
          </section>

          <section className="card">
            <div className="card-head">
              <div>
                <h2 className="card-title">批准</h2>
                <p className="card-sub">批准後報告內容將被鎖定，只可匯出 Word。</p>
              </div>
            </div>

            {isDraft ? (
              <div className="approve-box">
                <div className="field">
                  <label htmlFor="approver-name">批准人姓名</label>
                  <input
                    id="approver-name"
                    className="input"
                    type="text"
                    value={approver}
                    onChange={(event) => {
                      setApprover(event.target.value);
                      setApproveError('');
                    }}
                    placeholder="例如：陳主任"
                    disabled={approving}
                    maxLength={80}
                  />
                </div>

                {approveError && (
                  <ErrorBanner
                    message={approveError}
                    onDismiss={() => setApproveError('')}
                  />
                )}

                {!checks.passed && (
                  <p className="hint-warn">
                    數字檢查未通過，請先修正後再批准。
                  </p>
                )}
                {checks.passed && dirty && (
                  <p className="field-hint">
                    有未儲存的修改，批准時會先自動儲存草稿並重新檢查數字。
                  </p>
                )}

                <button
                  type="button"
                  className="btn btn-primary btn-block"
                  onClick={handleApprove}
                  disabled={busy || !checks.passed || !approver.trim()}
                >
                  {approving ? (
                    <>
                      <Spinner />
                      批准中…
                    </>
                  ) : (
                    <>
                      <Icon name="shield" size={16} />
                      批准報告
                    </>
                  )}
                </button>
              </div>
            ) : (
              <div className="approved-box">
                <div className="check-pass">
                  <Icon name="check" size={20} />
                  <span>已批准</span>
                </div>
                <dl className="approved-meta">
                  <div>
                    <dt>批准人</dt>
                    <dd>{report.approved_by || '—'}</dd>
                  </div>
                  <div>
                    <dt>批准時間</dt>
                    <dd>{formatDateTime(report.approved_at)}</dd>
                  </div>
                  <div>
                    <dt>版本</dt>
                    <dd>v{report.version}</dd>
                  </div>
                </dl>
              </div>
            )}
          </section>

          <section className="card">
            <div className="card-head">
              <div>
                <h2 className="card-title">匯出</h2>
                <p className="card-sub">只限已批准的報告匯出 Word 文件。</p>
              </div>
            </div>

            {isDraft ? (
              <>
                <button
                  type="button"
                  className="btn btn-primary btn-block"
                  disabled
                  title="請先批准報告再匯出"
                >
                  <Icon name="download" size={16} />
                  匯出 Word
                </button>
                <p className="field-hint export-hint">
                  請先完成批准，匯出按鈕才會啟用。
                </p>
              </>
            ) : (
              <a
                className="btn btn-primary btn-block"
                href={`/api/reports/${report.id}/export.docx`}
                download={`report-${report.id}.docx`}
                onClick={handleExportClick}
              >
                <Icon name="download" size={16} />
                匯出 Word
              </a>
            )}
          </section>

          <section className="card">
            <div className="card-head">
              <div>
                <h2 className="card-title">審計記錄</h2>
                <p className="card-sub">此報告的操作記錄，最新在前。</p>
              </div>
              <button
                type="button"
                className="icon-btn"
                onClick={loadAudit}
                aria-label="重新整理審計記錄"
                disabled={auditLoading}
              >
                <Icon name="refresh" size={16} />
              </button>
            </div>

            {auditError && (
              <ErrorBanner message={auditError} onDismiss={() => setAuditError('')} />
            )}

            {auditLoading && audit.length === 0 ? (
              <LoadingBlock label="載入審計記錄中…" />
            ) : audit.length === 0 ? (
              !auditError && <p className="field-hint">暫時沒有審計記錄。</p>
            ) : (
              <ul className="audit-list">
                {audit.map((entry) => {
                  const detailText = describeDetail(entry.detail);
                  return (
                    <li className="audit-item" key={entry.id}>
                      <div className="audit-action">
                        {ACTION_LABELS[entry.action] || entry.action}
                      </div>
                      <div className="audit-meta">
                        {entry.actor || '系統'}・{formatDateTime(entry.timestamp)}
                      </div>
                      {detailText && <div className="audit-detail">{detailText}</div>}
                    </li>
                  );
                })}
              </ul>
            )}
          </section>
        </aside>
      </div>
    </div>
  );
}
