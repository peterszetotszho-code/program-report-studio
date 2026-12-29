// Thin fetch wrapper around the FastAPI contract in docs/CONTRACT.md.
// Every failure surfaces the API `detail` text so the UI can show it verbatim.

function buildQuery(params) {
  const search = new URLSearchParams();
  Object.entries(params || {}).forEach(([key, value]) => {
    if (value !== undefined && value !== null && String(value).trim() !== '') {
      search.set(key, String(value).trim());
    }
  });
  const query = search.toString();
  return query ? `?${query}` : '';
}

async function parseBody(response) {
  if (response.status === 204) return null;
  const contentType = response.headers.get('content-type') || '';
  if (contentType.includes('application/json')) {
    try {
      return await response.json();
    } catch {
      return null;
    }
  }
  try {
    const text = await response.text();
    return text || null;
  } catch {
    return null;
  }
}

function extractDetail(data, status) {
  if (data && typeof data === 'object' && 'detail' in data) {
    const detail = data.detail;
    if (typeof detail === 'string' && detail.trim()) return detail;
    if (Array.isArray(detail)) {
      const messages = detail
        .map((item) => (item && typeof item === 'object' ? item.msg : String(item)))
        .filter(Boolean);
      if (messages.length) return messages.join('；');
    }
    if (detail !== null && detail !== undefined) {
      return typeof detail === 'string' ? detail : JSON.stringify(detail);
    }
  }
  if (typeof data === 'string' && data.trim() && data.length < 300) return data.trim();
  return `請求失敗（HTTP ${status}）`;
}

export async function api(path, { method = 'GET', body, headers, signal } = {}) {
  const init = { method, headers: { ...(headers || {}) }, signal };
  if (body !== undefined) {
    if (body instanceof FormData) {
      init.body = body;
    } else {
      init.headers['Content-Type'] = 'application/json';
      init.body = JSON.stringify(body);
    }
  }

  let response;
  try {
    response = await fetch(path, init);
  } catch (error) {
    if (error && error.name === 'AbortError') throw error;
    throw new Error('無法連線至伺服器，請確認後端服務已啟動');
  }

  const data = await parseBody(response);
  if (!response.ok) {
    const error = new Error(extractDetail(data, response.status));
    error.status = response.status;
    error.detail = error.message;
    throw error;
  }
  return data;
}

// Health
export function getHealth() {
  return api('/api/health');
}

// Imports
export function uploadImport(file) {
  const form = new FormData();
  form.append('file', file);
  return api('/api/imports', { method: 'POST', body: form });
}

export function getImports() {
  return api('/api/imports');
}

// Activities
export function getActivities({ from, to, category } = {}) {
  return api(`/api/activities${buildQuery({ from, to, category })}`);
}

export function createActivity(payload) {
  return api('/api/activities', { method: 'POST', body: payload });
}

export function updateActivity(id, payload) {
  return api(`/api/activities/${id}`, { method: 'PUT', body: payload });
}

export function deleteActivity(id) {
  return api(`/api/activities/${id}`, { method: 'DELETE' });
}

// Stats
export function getStats({ from, to } = {}) {
  return api(`/api/stats/summary${buildQuery({ from, to })}`);
}

// Reports
export function generateReport({ from, to, title }) {
  const payload = { from, to };
  if (title && title.trim()) payload.title = title.trim();
  return api('/api/reports/generate', { method: 'POST', body: payload });
}

export function getReports() {
  return api('/api/reports');
}

export function getReport(id) {
  return api(`/api/reports/${id}`);
}

export function updateReport(id, payload) {
  return api(`/api/reports/${id}`, { method: 'PUT', body: payload });
}

export function approveReport(id, approvedBy) {
  return api(`/api/reports/${id}/approve`, {
    method: 'POST',
    body: { approved_by: approvedBy },
  });
}

// Audit
export function getAuditLog({ reportId, limit } = {}) {
  return api(`/api/audit-log${buildQuery({ report_id: reportId, limit })}`);
}
