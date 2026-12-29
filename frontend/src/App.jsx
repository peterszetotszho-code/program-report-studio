import { useCallback, useEffect, useState } from 'react';
import ImportPage from './pages/ImportPage';
import ActivitiesPage from './pages/ActivitiesPage';
import StatsPage from './pages/StatsPage';
import ReportsPage from './pages/ReportsPage';
import { Icon } from './components/Icons';

const NAV_ITEMS = [
  { key: 'imports', label: '匯入資料', icon: 'upload' },
  { key: 'activities', label: '活動記錄', icon: 'list' },
  { key: 'stats', label: '統計圖表', icon: 'chart' },
  { key: 'reports', label: '服務報告', icon: 'document' },
];

const VIEW_TITLES = {
  imports: '匯入資料',
  activities: '活動記錄',
  stats: '統計圖表',
  reports: '服務報告',
};

function parseHash() {
  const raw = window.location.hash.replace(/^#\/?/, '');
  const parts = raw.split('/').filter(Boolean);
  const view = NAV_ITEMS.some((item) => item.key === parts[0]) ? parts[0] : 'imports';
  let reportId = null;
  if (view === 'reports' && parts[1]) {
    const parsed = Number(parts[1]);
    if (Number.isInteger(parsed) && parsed > 0) reportId = parsed;
  }
  return { view, reportId };
}

export default function App() {
  const [route, setRoute] = useState(parseHash);

  useEffect(() => {
    const onHashChange = () => setRoute(parseHash());
    window.addEventListener('hashchange', onHashChange);
    return () => window.removeEventListener('hashchange', onHashChange);
  }, []);

  useEffect(() => {
    document.title = `${VIEW_TITLES[route.view] || '匯入資料'}｜NGO 服務報告助手`;
    window.scrollTo({ top: 0 });
  }, [route.view, route.reportId]);

  const navigate = useCallback((path) => {
    const target = `#/${path}`;
    if (window.location.hash !== target) window.location.hash = target;
  }, []);

  let page;
  if (route.view === 'activities') page = <ActivitiesPage />;
  else if (route.view === 'stats') page = <StatsPage />;
  else if (route.view === 'reports') {
    page = <ReportsPage reportId={route.reportId} navigate={navigate} />;
  } else page = <ImportPage />;

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <span className="brand-mark" aria-hidden="true">
            <Icon name="document" size={22} />
          </span>
          <div className="brand-text">
            <div className="brand-name">NGO 服務報告助手</div>
            <div className="brand-sub">數字由程式計算・AI 只寫文字・人手指令審批</div>
          </div>
        </div>

        <nav className="nav" aria-label="主要導覽">
          <p className="nav-label">工作流程</p>
          {NAV_ITEMS.map((item) => {
            const active = route.view === item.key;
            return (
              <a
                key={item.key}
                href={`#/${item.key}`}
                className={active ? 'active' : undefined}
                aria-current={active ? 'page' : undefined}
              >
                <Icon name={item.icon} size={18} />
                <span>{item.label}</span>
              </a>
            );
          })}
        </nav>

        <div className="sidebar-foot">
          <p className="sidebar-foot-title">晴光社區服務中心</p>
          <p>內部營運工具・示範資料</p>
        </div>
      </aside>

      <main className="main">
        <div className="main-inner">{page}</div>
      </main>
    </div>
  );
}
