import { useState } from 'react';
import ErrorBanner from './ErrorBanner';
import { Spinner } from './Loading';

export const EMPTY_ACTIVITY_FORM = {
  date: '',
  title: '',
  category: '',
  participants: '',
  volunteers: '',
  volunteer_hours: '',
  notes: '',
};

export function activityToForm(activity) {
  return {
    date: activity.date || '',
    title: activity.title || '',
    category: activity.category || '',
    participants: activity.participants ?? '',
    volunteers: activity.volunteers ?? '',
    volunteer_hours: activity.volunteer_hours ?? '',
    notes: activity.notes || '',
  };
}

function parseNonNegative(value, { integer = false } = {}) {
  const text = String(value ?? '').trim();
  if (text === '') return null;
  const number = Number(text);
  if (!Number.isFinite(number) || number < 0) return null;
  if (integer && !Number.isInteger(number)) return null;
  return number;
}

export function validateActivityForm(values) {
  const errors = [];
  const date = String(values.date || '').trim();
  if (!/^\d{4}-\d{2}-\d{2}$/.test(date)) errors.push('日期必須為 YYYY-MM-DD 格式');
  const title = String(values.title || '').trim();
  const category = String(values.category || '').trim();
  if (!title) errors.push('請填寫活動名稱');
  if (!category) errors.push('請填寫類別');

  const participants = parseNonNegative(values.participants, { integer: true });
  const volunteers = parseNonNegative(values.volunteers, { integer: true });
  const volunteerHours = parseNonNegative(values.volunteer_hours);

  if (participants === null) errors.push('參加人數必須為非負整數');
  if (volunteers === null) errors.push('義工人數必須為非負整數');
  if (volunteerHours === null) errors.push('義工時數必須為非負數字');
  if (volunteers === 0 && volunteerHours !== null && volunteerHours > 0) {
    errors.push('義工人數為 0 但義工時數大於 0');
  }

  if (errors.length > 0) return { ok: false, errors };
  return {
    ok: true,
    payload: {
      date,
      title,
      category,
      participants,
      volunteers,
      volunteer_hours: volunteerHours,
      notes: String(values.notes || '').trim(),
    },
  };
}

export default function ActivityForm({ initial, submitting, error, onSubmit, onCancel }) {
  const [values, setValues] = useState(initial || EMPTY_ACTIVITY_FORM);
  const [localErrors, setLocalErrors] = useState([]);

  const setField = (name, value) => {
    setValues((previous) => ({ ...previous, [name]: value }));
  };

  function handleSubmit(event) {
    event.preventDefault();
    const result = validateActivityForm(values);
    if (!result.ok) {
      setLocalErrors(result.errors);
      return;
    }
    setLocalErrors([]);
    onSubmit(result.payload);
  }

  const errorsToShow = localErrors.length > 0 ? localErrors : error ? [error] : [];

  return (
    <form className="form" onSubmit={handleSubmit} noValidate>
      {errorsToShow.length > 0 && <ErrorBanner message={errorsToShow.join('；')} />}
      <div className="form-grid">
        <div className="field">
          <label htmlFor="activity-date">日期</label>
          <input
            id="activity-date"
            className="input"
            type="date"
            value={values.date}
            onChange={(event) => setField('date', event.target.value)}
          />
        </div>
        <div className="field">
          <label htmlFor="activity-category">類別</label>
          <input
            id="activity-category"
            className="input"
            type="text"
            value={values.category}
            onChange={(event) => setField('category', event.target.value)}
            placeholder="例如：長者服務"
            maxLength={60}
          />
        </div>
        <div className="field span-2">
          <label htmlFor="activity-title">活動名稱</label>
          <input
            id="activity-title"
            className="input"
            type="text"
            value={values.title}
            onChange={(event) => setField('title', event.target.value)}
            placeholder="例如：長者中心書法班"
            maxLength={160}
            autoFocus
          />
        </div>
      </div>

      <div className="form-grid form-grid-3 numeric-grid">
        <div className="field">
          <label htmlFor="activity-participants">參加人數</label>
          <input
            id="activity-participants"
            className="input"
            type="number"
            min="0"
            step="1"
            inputMode="numeric"
            value={values.participants}
            onChange={(event) => setField('participants', event.target.value)}
            placeholder="0"
          />
        </div>
        <div className="field">
          <label htmlFor="activity-volunteers">義工人數</label>
          <input
            id="activity-volunteers"
            className="input"
            type="number"
            min="0"
            step="1"
            inputMode="numeric"
            value={values.volunteers}
            onChange={(event) => setField('volunteers', event.target.value)}
            placeholder="0"
          />
        </div>
        <div className="field">
          <label htmlFor="activity-hours">義工時數</label>
          <input
            id="activity-hours"
            className="input"
            type="number"
            min="0"
            step="0.01"
            inputMode="decimal"
            value={values.volunteer_hours}
            onChange={(event) => setField('volunteer_hours', event.target.value)}
            placeholder="0"
          />
        </div>
      </div>
      <p className="field-hint numeric-hint">
        參加人數及義工人數須為非負整數；義工時數可輸入小數。義工人數為 0 時，義工時數必須為 0。
      </p>

      <div className="field">
        <label htmlFor="activity-notes">備註（選填）</label>
        <textarea
          id="activity-notes"
          className="input"
          rows={3}
          value={values.notes}
          onChange={(event) => setField('notes', event.target.value)}
          placeholder="例如：與區議員辦事處合辦"
          maxLength={500}
        />
      </div>

      <div className="modal-footer">
        <button
          type="button"
          className="btn btn-ghost"
          onClick={onCancel}
          disabled={submitting}
        >
          取消
        </button>
        <button type="submit" className="btn btn-primary" disabled={submitting}>
          {submitting ? (
            <>
              <Spinner />
              儲存中…
            </>
          ) : (
            '儲存活動'
          )}
        </button>
      </div>
    </form>
  );
}
