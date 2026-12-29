import { useCallback, useEffect, useState } from 'react';
import {
  createActivity,
  deleteActivity,
  getActivities,
  updateActivity,
} from '../api';
import ActivityForm, {
  activityToForm,
} from '../components/ActivityForm';
import ErrorBanner from '../components/ErrorBanner';
import EmptyState from '../components/EmptyState';
import Modal from '../components/Modal';
import PageHeader from '../components/PageHeader';
import LoadingBlock, { Spinner } from '../components/Loading';
import { Icon } from '../components/Icons';
import { formatHours, formatNumber } from '../utils/format';

const EMPTY_FILTERS = { from: '', to: '', category: '' };

export default function ActivitiesPage() {
  const [filterForm, setFilterForm] = useState(EMPTY_FILTERS);
  const [query, setQuery] = useState(EMPTY_FILTERS);

  const [activities, setActivities] = useState([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [requestKey, setRequestKey] = useState(0);
  const [categories, setCategories] = useState([]);

  const [actionError, setActionError] = useState('');
  const [notice, setNotice] = useState('');
  const [deletingId, setDeletingId] = useState(null);

  const [modal, setModal] = useState(null);
  const [formError, setFormError] = useState('');
  const [formSubmitting, setFormSubmitting] = useState(false);

  // Debounce filter changes into the applied query.
  useEffect(() => {
    const timer = setTimeout(() => {
      setQuery((previous) =>
        previous.from === filterForm.from &&
        previous.to === filterForm.to &&
        previous.category === filterForm.category
          ? previous
          : { ...filterForm },
      );
    }, 300);
    return () => clearTimeout(timer);
  }, [filterForm]);

  const refreshCategories = useCallback(async () => {
    try {
      const all = await getActivities();
      const unique = Array.from(
        new Set(
          (Array.isArray(all) ? all : [])
            .map((activity) => activity.category)
            .filter(Boolean),
        ),
      ).sort((a, b) => a.localeCompare(b, 'zh-HK'));
      setCategories(unique);
    } catch {
      // Category suggestions are optional; the main table surfaces errors.
    }
  }, []);

  useEffect(() => {
    refreshCategories();
  }, [refreshCategories]);

  useEffect(() => {
    let ignore = false;
    setLoading(true);
    setLoadError('');
    getActivities(query)
      .then((data) => {
        if (!ignore) setActivities(Array.isArray(data) ? data : []);
      })
      .catch((err) => {
        if (!ignore) {
          setLoadError(err.message);
          setActivities([]);
        }
      })
      .finally(() => {
        if (!ignore) setLoading(false);
      });
    return () => {
      ignore = true;
    };
  }, [query, requestKey]);

  const reload = () => setRequestKey((key) => key + 1);

  const hasFilter = Boolean(query.from || query.to || query.category);

  function clearFilters() {
    setFilterForm(EMPTY_FILTERS);
    setQuery(EMPTY_FILTERS);
  }

  function openCreate() {
    setFormError('');
    setModal({ mode: 'create' });
  }

  function openEdit(activity) {
    setFormError('');
    setModal({ mode: 'edit', activity });
  }

  function closeModal() {
    if (formSubmitting) return;
    setModal(null);
    setFormError('');
  }

  async function handleFormSubmit(payload) {
    if (!modal) return;
    setFormSubmitting(true);
    setFormError('');
    try {
      if (modal.mode === 'edit') {
        await updateActivity(modal.activity.id, payload);
      } else {
        await createActivity(payload);
      }
      const wasEdit = modal.mode === 'edit';
      setModal(null);
      setActionError('');
      setNotice(wasEdit ? '活動記錄已更新。' : '已新增活動記錄。');
      reload();
      refreshCategories();
    } catch (err) {
      setFormError(err.message);
    } finally {
      setFormSubmitting(false);
    }
  }

  async function handleDelete(activity) {
    const confirmed = window.confirm(
      `確定要刪除「${activity.title}」（${activity.date}）嗎？此操作無法復原。`,
    );
    if (!confirmed) return;
    setDeletingId(activity.id);
    setActionError('');
    setNotice('');
    try {
      await deleteActivity(activity.id);
      setNotice('已刪除活動記錄。');
      reload();
      refreshCategories();
    } catch (err) {
      setActionError(err.message);
    } finally {
      setDeletingId(null);
    }
  }

  return (
    <div className="stack">
      <PageHeader
        eyebrow="資料管理"
        title="活動記錄"
        description="查詢、新增、修改及刪除服務活動。日期篩選包含首尾兩日，留空代表不限。"
      />

      {actionError && (
        <ErrorBanner message={actionError} onDismiss={() => setActionError('')} />
      )}
      {notice && (
        <ErrorBanner
          tone="success"
          message={notice}
          onDismiss={() => setNotice('')}
        />
      )}

      <section className="card">
        <div className="filters">
          <div className="field">
            <label htmlFor="filter-from">由日期</label>
            <input
              id="filter-from"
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
            <label htmlFor="filter-to">至日期</label>
            <input
              id="filter-to"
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
          <div className="field">
            <label htmlFor="filter-category">類別</label>
            <input
              id="filter-category"
              className="input"
              type="text"
              list="activity-categories"
              value={filterForm.category}
              onChange={(event) =>
                setFilterForm((previous) => ({
                  ...previous,
                  category: event.target.value,
                }))
              }
              placeholder="全部類別"
              maxLength={60}
            />
            <datalist id="activity-categories">
              {categories.map((category) => (
                <option key={category} value={category} />
              ))}
            </datalist>
          </div>
          <div className="filter-actions">
            <button
              type="button"
              className="btn btn-ghost"
              onClick={clearFilters}
              disabled={!filterForm.from && !filterForm.to && !filterForm.category && !hasFilter}
            >
              清除篩選
            </button>
          </div>
        </div>
        <p className="field-hint filter-hint">變更篩選條件後會自動更新列表。</p>
      </section>

      <section className="card">
        <div className="card-head">
          <div>
            <h2 className="card-title">活動列表</h2>
            <p className="card-sub">
              {loading
                ? '正在載入…'
                : `共 ${activities.length} 筆活動${hasFilter ? '（已套用篩選）' : ''}`}
            </p>
          </div>
          <div className="card-actions">
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              onClick={reload}
              disabled={loading}
            >
              <Icon name="refresh" size={15} />
              重新整理
            </button>
            <button type="button" className="btn btn-primary" onClick={openCreate}>
              <Icon name="plus" size={16} />
              新增活動
            </button>
          </div>
        </div>

        {loadError && (
          <ErrorBanner message={loadError} onDismiss={() => setLoadError('')} />
        )}

        {loading && activities.length === 0 && !loadError ? (
          <LoadingBlock label="載入活動記錄中…" />
        ) : activities.length === 0 ? (
          loadError ? null : (
            <EmptyState
              icon="list"
              title={hasFilter ? '找不到符合條件的活動' : '目前沒有活動記錄'}
              description={
                hasFilter
                  ? '試試調整日期或清除篩選條件。'
                  : '可按「新增活動」建立第一筆記錄，或到「匯入資料」上傳 CSV / XLSX 檔案。'
              }
            />
          )
        ) : (
          <div className="table-wrap">
            <table className="data activities-table">
              <caption className="visually-hidden">活動記錄列表</caption>
              <thead>
                <tr>
                  <th>日期</th>
                  <th>活動名稱</th>
                  <th>類別</th>
                  <th className="num">參加人數</th>
                  <th className="num">義工人數</th>
                  <th className="num">義工時數</th>
                  <th>備註</th>
                  <th>操作</th>
                </tr>
              </thead>
              <tbody>
                {activities.map((activity) => (
                  <tr key={activity.id}>
                    <td className="nowrap">{activity.date}</td>
                    <td className="cell-title">{activity.title}</td>
                    <td>
                      <span className="badge badge-neutral">{activity.category}</span>
                    </td>
                    <td className="num">{formatNumber(activity.participants)}</td>
                    <td className="num">{formatNumber(activity.volunteers)}</td>
                    <td className="num">{formatHours(activity.volunteer_hours)}</td>
                    <td className="cell-note" title={activity.notes || ''}>
                      {activity.notes || '—'}
                    </td>
                    <td>
                      <div className="row-actions">
                        <button
                          type="button"
                          className="btn btn-ghost btn-sm"
                          onClick={() => openEdit(activity)}
                        >
                          <Icon name="edit" size={14} />
                          編輯
                        </button>
                        <button
                          type="button"
                          className="btn btn-danger btn-sm"
                          onClick={() => handleDelete(activity)}
                          disabled={deletingId === activity.id}
                        >
                          <Icon name="trash" size={14} />
                          {deletingId === activity.id ? '刪除中…' : '刪除'}
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {loading && activities.length > 0 && (
          <div className="table-updating" role="status" aria-live="polite">
            <Spinner />
            更新中…
          </div>
        )}
      </section>

      {modal && (
        <Modal
          title={modal.mode === 'edit' ? '編輯活動' : '新增活動'}
          subtitle={
            modal.mode === 'edit'
              ? `修改「${modal.activity.title}」的資料`
              : '填寫活動資料，儲存後會即時更新列表及統計。'
          }
          onClose={closeModal}
        >
          <ActivityForm
            key={modal.mode === 'edit' ? modal.activity.id : 'new'}
            initial={
              modal.mode === 'edit'
                ? activityToForm(modal.activity)
                : undefined
            }
            submitting={formSubmitting}
            error={formError}
            onSubmit={handleFormSubmit}
            onCancel={closeModal}
          />
        </Modal>
      )}
    </div>
  );
}
