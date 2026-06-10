import { useState, useEffect, useCallback } from 'react';
import { I } from './components/icons';
import { JobDrawer } from './components/JobDrawer';
import { Landing } from './pages/Landing';
import { Upload } from './pages/Upload';
import { JobsList } from './pages/JobsList';
import { Activity } from './pages/Activity';
import { Settings } from './pages/Settings';
import { Login } from './pages/Login';
import { UserManagement } from './pages/UserManagement';
import { AuthProvider, useAuth } from './contexts/AuthContext';
import { useJobPolling } from './hooks/useJobPolling';
import { conversionAPI } from './services/api';
import type { UIJob, AppSettings } from './types/api';

type Route = 'landing' | 'upload' | 'list' | 'activity' | 'settings' | 'users';

interface Toast { id: number; msg: string; kind: string; }

function AppShell() {
  const { user, isAdmin, logout } = useAuth();
  const [route, setRoute] = useState<Route>('landing');
  const { jobs, setJobs, loading, refetch, updateJobLocally } = useJobPolling();
  const [openId, setOpenId] = useState<string | null>(null);
  const [toasts, setToasts] = useState<Toast[]>([]);
  const [userMenuOpen, setUserMenuOpen] = useState(false);
  const [sidebarExpanded, setSidebarExpanded] = useState(false);
  const [settings, setSettings] = useState<AppSettings>({
    defaultModel: 'gpt-5-mini',
    validation: 'strict',
    priority: 'normal',
    autoRetry: true,
    emailOnFail: true,
    emailOnComplete: false,
    retentionDays: 30,
  });

  // Close user menu on outside click
  useEffect(() => {
    if (!userMenuOpen) return;
    const h = (e: MouseEvent) => {
      if (!(e.target as Element).closest('.user-menu-wrap')) setUserMenuOpen(false);
    };
    document.addEventListener('mousedown', h);
    return () => document.removeEventListener('mousedown', h);
  }, [userMenuOpen]);

  // Esc to close drawer
  useEffect(() => {
    const h = (e: KeyboardEvent) => { if (e.key === 'Escape') setOpenId(null); };
    window.addEventListener('keydown', h);
    return () => window.removeEventListener('keydown', h);
  }, []);

  // Redirect non-admins away from admin-only routes
  useEffect(() => {
    if (!isAdmin && (route === 'settings' || route === 'users')) {
      setRoute('landing');
    }
  }, [isAdmin, route]);

  function pushToast(msg: string, kind = '') {
    const id = Date.now() + Math.random();
    setToasts(ts => [...ts, { id, msg, kind }]);
    setTimeout(() => setToasts(ts => ts.filter(t => t.id !== id)), 3200);
  }

  function handleJobCreated(jobId: string, fileName: string, fileSize: number, sourceType: string) {
    pushToast(`Job ${jobId.slice(0, 14)}… queued`, 'success');
    setRoute('list');
    const placeholder: UIJob = {
      id: jobId,
      fileName,
      fileSize,
      sourceType,
      status: 'queued',
      progress: 0,
      currentStageIndex: 0,
      stageProgress: 0,
      inputTokens: 0,
      outputTokens: 0,
      model: { name: 'GPT-5 Mini', provider: 'OpenAI' },
      createdAt: Date.now(),
      durationsMs: { parse: null, normalize: null, classify: null, transform: null, enrich: null, validate: null },
      stages: [],
      cost_usd: 0,
    };
    setJobs(prev => [placeholder, ...prev]);
    setTimeout(() => refetch(), 1500);
  }

  const handleStop = useCallback(async (id: string) => {
    try {
      updateJobLocally(id, { status: 'paused' });
      await conversionAPI.cancelJob(id);
      pushToast('Job stopped', 'success');
      setTimeout(() => refetch(), 1500);
    } catch {
      pushToast('Stop failed', 'error');
      setTimeout(() => refetch(), 1000);
    }
  }, [updateJobLocally, refetch]);

  const handleDelete = useCallback(async (id: string) => {
    try {
      await conversionAPI.deleteJob(id);
      setJobs(prev => prev.filter(j => j.id !== id));
      if (openId === id) setOpenId(null);
      pushToast('Job deleted', 'success');
    } catch {
      pushToast('Delete failed', 'error');
    }
  }, [openId, setJobs]);

  const handleRetry = useCallback(async (id: string) => {
    try {
      await conversionAPI.retryJob(id);
      pushToast('Job restarted', 'success');
      setTimeout(() => refetch(), 800);
    } catch {
      pushToast('Could not restart job', 'error');
    }
  }, [refetch]);

  const handleDownload = useCallback(async (job: UIJob) => {
    try {
      const blob = await conversionAPI.downloadFile(job.id);
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = job.fileName.replace(/\.(xml|json)$/i, '') + '.icc-v2.xml';
      a.click();
      URL.revokeObjectURL(url);
      pushToast('Downloaded ICC v2 XML', 'success');
    } catch {
      pushToast('Download failed', 'error');
    }
  }, []);

  const counts: Record<string, number> = { all: jobs.length };
  jobs.forEach(j => { counts[j.status] = (counts[j.status] ?? 0) + 1; });

  const openJob = jobs.find(j => j.id === openId) ?? null;

  function handleOpenJob(id: string) {
    setOpenId(id);
    if (route !== 'list') setRoute('list');
  }

  function handleViewExistingJob(id: string) {
    setOpenId(id);
    setRoute('list');
    pushToast('Showing previously converted job', 'success');
  }

  function handleLogout() {
    setUserMenuOpen(false);
    logout();
    pushToast('Signed out', 'success');
  }

  return (
    <div className={`app ${sidebarExpanded ? 'sidebar-expanded' : ''}`}>
      {/* Header */}
      <header className="header">
        <button className="hamb" aria-label="Toggle menu" onClick={() => setSidebarExpanded(s => !s)}>
          <I.Menu />
        </button>
        <div className="brand" onClick={() => setRoute('landing')}>
          <img src="/logo.svg" alt="ICC XML v2 Generator" className="brand-mark" style={{height: '32px', display: 'block'}} />
        </div>
        <div className="header-title">
          ICC XML
          <span className="ht-v2">V2</span>
          <span className="ht-gen">Generator</span>
        </div>
        <div className="header-right">
          <div className="user-menu-wrap">
            <button
              className={`user-chip ${userMenuOpen ? 'open' : ''}`}
              onClick={() => setUserMenuOpen(o => !o)}
              aria-haspopup="menu"
              aria-expanded={userMenuOpen}
            >
              <span className="avatar">{user?.username?.[0]?.toUpperCase() ?? 'U'}</span>
              <span style={{ fontSize: 13 }}>{user?.username ?? 'User'}</span>
              <I.Chevron />
            </button>
            {userMenuOpen && (
              <div className="user-menu" role="menu">
                <div className="um-head">
                  <span className="avatar lg">{user?.username?.[0]?.toUpperCase() ?? 'U'}</span>
                  <div>
                    <div className="um-name">{user?.username}</div>
                    <div className="um-email">{user?.email || (isAdmin ? 'Administrator' : 'User')}</div>
                  </div>
                </div>
                <div className="um-sep" />
                {isAdmin && (
                  <>
                    <button className="um-item" onClick={() => { setUserMenuOpen(false); setRoute('users'); }}>
                      <I.User /> User Management
                    </button>
                    <button className="um-item" onClick={() => { setUserMenuOpen(false); setRoute('settings'); }}>
                      <I.Settings /> Settings
                    </button>
                  </>
                )}
                <div className="um-sep" />
                <button className="um-item danger" onClick={handleLogout}>
                  <I.Logout /> Sign out
                </button>
              </div>
            )}
          </div>
        </div>
      </header>

      {/* Sidebar */}
      <aside className="sidebar">
        <button className={`nav-item ${route === 'landing' ? 'active' : ''}`} onClick={() => setRoute('landing')}>
          <I.Search />
          <span className="nav-label">Home</span>
          <span className="nav-tip">Home</span>
        </button>
        <button className={`nav-item ${route === 'upload' ? 'active' : ''}`} onClick={() => setRoute('upload')}>
          <I.Play />
          <span className="nav-label">Start parsing</span>
          <span className="nav-tip">Start parsing</span>
        </button>
        <button className={`nav-item ${route === 'list' ? 'active' : ''}`} onClick={() => setRoute('list')}>
          <I.List />
          <span className="nav-label">Jobs <span className="nav-badge">{counts.all}</span></span>
          <span className="nav-tip">Jobs ({counts.all})</span>
        </button>
        <button className={`nav-item ${route === 'activity' ? 'active' : ''}`} onClick={() => setRoute('activity')}>
          <I.Activity />
          <span className="nav-label">Activity</span>
          <span className="nav-tip">Activity</span>
        </button>
        <div className="spacer" />
        {isAdmin && (
          <>
            <button className={`nav-item ${route === 'users' ? 'active' : ''}`} onClick={() => setRoute('users')}>
              <I.User />
              <span className="nav-label">Users</span>
              <span className="nav-tip">Users</span>
            </button>
            <button className={`nav-item ${route === 'settings' ? 'active' : ''}`} onClick={() => setRoute('settings')}>
              <I.Settings />
              <span className="nav-label">Settings</span>
              <span className="nav-tip">Settings</span>
            </button>
          </>
        )}
      </aside>

      {/* Main content */}
      <main className="main">
        {loading && jobs.length === 0 && route === 'list' && (
          <div style={{ color: 'var(--muted)', fontSize: 13, padding: '20px 0' }}>Loading jobs…</div>
        )}

        {route === 'landing' && (
          <Landing
            onPickStart={() => setRoute('upload')}
            onPickList={() => setRoute('list')}
            jobCount={jobs.length}
          />
        )}

        {route === 'upload' && (
          <Upload onJobCreated={handleJobCreated} onViewExistingJob={handleViewExistingJob} onBack={() => setRoute('landing')} />
        )}

        {route === 'list' && (
          <JobsList
            jobs={jobs}
            onOpen={setOpenId}
            onStop={handleStop}
            onDelete={handleDelete}
            onRetry={handleRetry}
            onDownload={handleDownload}
            onNewConversion={() => setRoute('upload')}
            onBack={() => setRoute('landing')}
          />
        )}

        {route === 'activity' && (
          <Activity
            jobs={jobs}
            onOpenJob={handleOpenJob}
            onGoList={() => setRoute('list')}
          />
        )}

        {isAdmin && route === 'settings' && (
          <Settings settings={settings} onChange={setSettings} onBack={() => setRoute('landing')} />
        )}

        {isAdmin && route === 'users' && (
          <UserManagement onBack={() => setRoute('landing')} />
        )}
      </main>

      {/* Job detail drawer */}
      {openJob && (
        <JobDrawer
          job={openJob}
          isAdmin={isAdmin}
          onClose={() => setOpenId(null)}
          onStop={handleStop}
          onDelete={handleDelete}
          onRetry={handleRetry}
          onDownload={handleDownload}
        />
      )}

      {/* Toast stack */}
      <div className="toast-stack">
        {toasts.map(t => (
          <div key={t.id} className={`toast ${t.kind}`}>{t.msg}</div>
        ))}
      </div>
    </div>
  );
}

export default function App() {
  return (
    <AuthProvider>
      <AppInner />
    </AuthProvider>
  );
}

function AppInner() {
  const { token } = useAuth();
  if (!token) return <Login />;
  return <AppShell />;
}
