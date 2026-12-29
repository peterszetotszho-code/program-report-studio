import { useCallback, useEffect, useRef, useState } from 'react';
import { getImports, uploadImport } from '../api';
import ErrorBanner from '../components/ErrorBanner';
import EmptyState from '../components/EmptyState';
import PageHeader from '../components/PageHeader';
import LoadingBlock, { Spinner } from '../components/Loading';
import { Icon } from '../components/Icons';
import { formatDateTime, formatFileSize, formatNumber } from '../utils/format';

const REQUIRED_COLUMNS = ['日期', '活動名稱', '類別', '參加人數', '義工人數', '義工時數', '備註'];

export default function ImportPage() {
  const [file, setFile] = useState(null);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState('');
  const [result, setResult] = useState(null);
  const [imports, setImports] = useState([]);
  const [importsLoading, setImportsLoading] = useState(true);
  const [importsError, setImportsError] = useState('');
  const fileInputRef = useRef(null);

  const loadImports = useCallback(async () => {
    setImportsLoading(true);
    setImportsError('');
    try {
      const data = await getImports();
      setImports(Array.isArray(data) ? data : []);
    } catch (err) {
      setImportsError(err.message);
    } finally {
      setImportsLoading(false);
    }
  }, []);

  useEffect(() => {
    loadImports();
  }, [loadImports]);

  function handleFileChange(event) {
    const selected = event.target.files && event.target.files[0];
    setFile(selected || null);
    setError('');
  }

  function clearFile() {
    setFile(null);
    setError('');
    if (fileInputRef.current) fileInputRef.current.value = '';
  }

  async function handleSubmit(event) {
    event.preventDefault();
    if (!file) {
      setError('請先選擇要匯入的 CSV 或 XLSX 檔案');
      return;
    }
    setUploading(true);
    setError('');
    setResult(null);
    try {
      const data = await uploadImport(file);
      setResult(data);
      setFile(null);
      if (fileInputRef.current) fileInputRef.current.value = '';
      loadImports();
    } catch (err) {
      setError(err.message);
    } finally {
      setUploading(false);
    }
  }

  const hasErrors = result && Array.isArray(result.errors) && result.errors.length > 0;

  return (
    <div className="stack">
      <PageHeader
        eyebrow="第一步"
        title="匯入資料"
        description="上傳活動記錄的 CSV 或 XLSX 檔案。系統會逐列驗證：有誤的資料列會被列出，其餘資料列照常匯入。"
      />

      <div className="import-grid">
        <div className="stack">
          <section className="card">
            <div className="card-head">
              <div>
                <h2 className="card-title">上傳活動記錄</h2>
                <p className="card-sub">支援 .csv 及 .xlsx，檔案大小上限 5 MB。</p>
              </div>
            </div>

            {error && (
              <ErrorBanner message={error} onDismiss={() => setError('')} />
            )}

            <form onSubmit={handleSubmit} className="upload-form">
              <label
                className={`file-picker${file ? ' has-file' : ''}`}
                htmlFor="import-file"
              >
                <span className="file-picker-icon">
                  <Icon name={file ? 'file' : 'upload'} size={22} />
                </span>
                <span className="file-picker-text">
                  <span className="file-picker-main">
                    {file ? file.name : '選擇 CSV 或 XLSX 檔案'}
                  </span>
                  <span className="file-picker-sub">
                    {file
                      ? `${formatFileSize(file.size)}・點擊可更換檔案`
                      : '點擊此處選擇檔案'}
                  </span>
                </span>
                <input
                  ref={fileInputRef}
                  id="import-file"
                  type="file"
                  accept=".csv,.xlsx"
                  onChange={handleFileChange}
                />
              </label>

              <div className="upload-actions">
                {file && (
                  <button
                    type="button"
                    className="btn btn-ghost"
                    onClick={clearFile}
                    disabled={uploading}
                  >
                    清除選擇
                  </button>
                )}
                <button
                  type="submit"
                  className="btn btn-primary"
                  disabled={!file || uploading}
                >
                  {uploading ? (
                    <>
                      <Spinner />
                      匯入中…
                    </>
                  ) : (
                    <>
                      <Icon name="upload" size={16} />
                      開始匯入
                    </>
                  )}
                </button>
              </div>
            </form>
          </section>

          {result && (
            <section className="card" aria-live="polite">
              <div className="card-head">
                <div>
                  <h2 className="card-title">匯入結果</h2>
                  <p className="card-sub">
                    {result.filename}・匯入編號 #{result.import_id}
                  </p>
                </div>
                {result.failed_rows > 0 ? (
                  <span className="badge badge-danger">部分資料列有誤</span>
                ) : (
                  <span className="badge badge-success">全部成功</span>
                )}
              </div>

              {hasErrors && (
                <ErrorBanner
                  message={`有 ${formatNumber(result.failed_rows)} 列資料未能匯入。請修正「錯誤明細」列出的問題後重新上傳；其餘 ${formatNumber(result.imported_rows)} 列已成功寫入。`}
                />
              )}

              <div className="summary-tiles">
                <div className="summary-tile">
                  <span className="summary-tile-label">總列數</span>
                  <span className="summary-tile-value">
                    {formatNumber(result.total_rows)}
                  </span>
                </div>
                <div className="summary-tile ok">
                  <span className="summary-tile-label">匯入成功數</span>
                  <span className="summary-tile-value">
                    {formatNumber(result.imported_rows)}
                  </span>
                </div>
                <div className={`summary-tile${result.failed_rows > 0 ? ' bad' : ''}`}>
                  <span className="summary-tile-label">失敗數</span>
                  <span className="summary-tile-value">
                    {formatNumber(result.failed_rows)}
                  </span>
                </div>
              </div>

              {hasErrors ? (
                <>
                  <h3 className="sub-title">錯誤明細</h3>
                  <div className="table-wrap">
                    <table className="data data-compact">
                      <caption className="visually-hidden">匯入錯誤明細</caption>
                      <thead>
                        <tr>
                          <th className="num">列號</th>
                          <th>欄位</th>
                          <th>訊息</th>
                        </tr>
                      </thead>
                      <tbody>
                        {result.errors.map((item, index) => (
                          <tr key={`${item.row_number}-${item.column}-${index}`}>
                            <td className="num">{item.row_number}</td>
                            <td className="nowrap">{item.column}</td>
                            <td>{item.message}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                  <p className="field-hint result-hint">
                    列號以試算表為準：標題列為第 1 列，第一筆資料為第 2 列。有誤的資料列不會寫入資料庫。
                  </p>
                </>
              ) : (
                <ErrorBanner
                  tone="success"
                  message="所有資料列均已通過驗證並成功匯入。"
                />
              )}
            </section>
          )}
        </div>

        <section className="card">
          <div className="card-head">
            <div>
              <h2 className="card-title">欄位格式說明</h2>
              <p className="card-sub">
                檔案第一列必須包含以下 7 個欄位標題（標題前後空白會被忽略）。
              </p>
            </div>
          </div>

          <div className="column-chips">
            {REQUIRED_COLUMNS.map((column) => (
              <code className="chip" key={column}>
                {column}
              </code>
            ))}
          </div>

          <ul className="rules">
            <li>
              <strong>日期</strong>：必填，格式為 YYYY-MM-DD 的有效日期（XLSX 可使用日期儲存格）。
            </li>
            <li>
              <strong>活動名稱、類別</strong>：必填，不可空白。
            </li>
            <li>
              <strong>參加人數、義工人數</strong>：必填，非負整數（不可有小數或負數）。
            </li>
            <li>
              <strong>義工時數</strong>：必填，非負數字，可含小數，例如 2.5。
            </li>
            <li>義工人數為 0 但義工時數大於 0，會被視為錯誤資料列。</li>
            <li>
              <strong>備註</strong>：選填，留空會儲存為空字串。
            </li>
            <li>相同內容（SHA-256 相同）的檔案不可重複匯入。</li>
          </ul>

          <div className="sample-links">
            <a
              className="btn btn-ghost btn-sm"
              href="/sample-data/activities_sample.csv"
              download
            >
              <Icon name="download" size={15} />
              下載範例 CSV
            </a>
            <a
              className="btn btn-ghost btn-sm"
              href="/sample-data/activities_with_errors.csv"
              download
            >
              <Icon name="download" size={15} />
              下載錯誤示範 CSV
            </a>
          </div>
        </section>
      </div>

      <section className="card">
        <div className="card-head">
          <div>
            <h2 className="card-title">最近匯入記錄</h2>
            <p className="card-sub">按時間由新至舊排列。</p>
          </div>
          <button
            type="button"
            className="btn btn-ghost btn-sm"
            onClick={loadImports}
            disabled={importsLoading}
          >
            <Icon name="refresh" size={15} />
            重新整理
          </button>
        </div>

        {importsError && (
          <ErrorBanner message={importsError} onDismiss={() => setImportsError('')} />
        )}

        {importsLoading && imports.length === 0 ? (
          <LoadingBlock label="載入匯入記錄中…" />
        ) : imports.length === 0 ? (
          !importsError && (
            <EmptyState
              icon="upload"
              title="尚未有匯入記錄"
              description="上傳第一個 CSV 或 XLSX 檔案後，記錄會顯示在這裡。"
            />
          )
        ) : (
          <div className="table-wrap">
            <table className="data">
              <caption className="visually-hidden">最近匯入記錄</caption>
              <thead>
                <tr>
                  <th>匯入時間</th>
                  <th>檔案名稱</th>
                  <th className="num">總列數</th>
                  <th className="num">匯入成功</th>
                  <th className="num">失敗</th>
                </tr>
              </thead>
              <tbody>
                {imports.map((item) => (
                  <tr key={item.id}>
                    <td className="nowrap">{formatDateTime(item.created_at)}</td>
                    <td>{item.filename}</td>
                    <td className="num">{formatNumber(item.total_rows)}</td>
                    <td className="num">{formatNumber(item.imported_rows)}</td>
                    <td
                      className={`num${item.failed_rows > 0 ? ' text-danger' : ''}`}
                    >
                      {formatNumber(item.failed_rows)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
