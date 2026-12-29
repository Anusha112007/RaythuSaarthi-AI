import React, { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Bell, Globe, LogOut, Menu, Moon, Sun, X } from 'lucide-react';
import { useApp } from '../contexts/AppContext';
import { apiFetch } from '../services/api';
import { BrandLogo } from '../components/UI';

export interface NavItem {
  id: string;
  label: string;
  icon: React.ReactNode;
  badge?: number;
}

interface DashboardLayoutProps {
  title: string;
  subtitle?: string;
  navItems: NavItem[];
  activeTab: string;
  onSelectTab: (id: string) => void;
  children: React.ReactNode;
}

export const DashboardLayout: React.FC<DashboardLayoutProps> = ({
  title,
  subtitle,
  navItems,
  activeTab,
  onSelectTab,
  children,
}) => {
  const { user, logout, lang, setLang, dark, toggleDark, lastWsEvent } = useApp();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [notifsOpen, setNotifsOpen] = useState(false);
  const [notifs, setNotifs] = useState<Array<{ id: string; title: string; message: string; is_read: boolean; created_at: string }>>([]);
  const navigate = useNavigate();

  const loadNotifs = () => {
    apiFetch('/api/notifications').then(setNotifs).catch(() => {});
  };

  useEffect(() => {
    loadNotifs();
  }, [lastWsEvent?.ts]);

  const unread = notifs.filter((n) => !n.is_read).length;

  const markRead = async (id: string) => {
    await apiFetch(`/api/notifications/${id}/read`, { method: 'POST' }).catch(() => {});
    setNotifs((prev) => prev.map((n) => (n.id === id ? { ...n, is_read: true } : n)));
  };

  const handleLogout = async () => {
    await logout();
    navigate('/login');
  };

  const sidebarContent = (
    <div className="flex h-full flex-col">
      <div className="flex h-16 items-center justify-between border-b border-sage-light/60 px-4 dark:border-emerald-900/60">
        <Link to="/" onClick={() => setMobileOpen(false)}>
          <BrandLogo />
        </Link>
        <button className="rounded-lg p-1.5 lg:hidden" onClick={() => setMobileOpen(false)} aria-label="Close sidebar">
          <X className="h-5 w-5" />
        </button>
      </div>
      <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-4" aria-label="Dashboard menu">
        {navItems.map((item) => {
          const active = item.id === activeTab;
          return (
            <button
              key={item.id}
              onClick={() => {
                onSelectTab(item.id);
                setMobileOpen(false);
              }}
              className={`flex w-full items-center justify-between rounded-xl px-3.5 py-2.5 text-sm font-semibold transition-colors ${
                active
                  ? 'bg-forest text-white shadow-sm'
                  : 'text-charcoal/80 hover:bg-forest-soft hover:text-forest dark:text-slate-200 dark:hover:bg-emerald-950/70'
              }`}
            >
              <span className="flex items-center gap-3 min-w-0">
                <span className="shrink-0">{item.icon}</span>
                <span className="truncate">{item.label}</span>
              </span>
              {item.badge !== undefined && item.badge > 0 && (
                <span className={`ml-2 rounded-full px-2 py-0.5 text-[11px] font-bold ${active ? 'bg-white/20 text-white' : 'bg-amberwarm text-white'}`}>
                  {item.badge}
                </span>
              )}
            </button>
          );
        })}
      </nav>
      <div className="border-t border-sage-light/60 p-4 dark:border-emerald-900/60">
        <div className="mb-3 rounded-xl bg-forest-soft/80 p-3 dark:bg-emerald-950/60">
          <p className="truncate text-sm font-bold text-charcoal dark:text-white">{user?.full_name}</p>
          <p className="text-xs font-medium capitalize text-forest dark:text-emerald-300">
            {user?.role.replace('_', ' ')} {user?.is_demo ? '• Demo' : ''}
          </p>
        </div>
        <button
          onClick={handleLogout}
          className="flex w-full items-center justify-center gap-2 rounded-xl border border-sage-light px-3 py-2 text-xs font-semibold text-red-700 hover:bg-red-50 dark:border-emerald-900 dark:text-red-400 dark:hover:bg-red-950/30"
        >
          <LogOut className="h-4 w-4" /> Sign Out
        </button>
      </div>
    </div>
  );

  return (
    <div className="flex min-h-screen bg-canvas dark:bg-[#0e1714]">
      {/* Desktop sidebar */}
      <aside className="sticky top-0 hidden h-screen w-64 shrink-0 border-r border-sage-light/80 bg-white dark:border-emerald-900/60 dark:bg-[#101c17] lg:block">
        {sidebarContent}
      </aside>

      {/* Mobile drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div className="fixed inset-0 bg-black/50" onClick={() => setMobileOpen(false)} />
          <aside className="relative z-10 h-full w-72 max-w-[85vw] bg-white shadow-2xl dark:bg-[#101c17]">
            {sidebarContent}
          </aside>
        </div>
      )}

      {/* Main area */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-16 items-center justify-between gap-4 border-b border-sage-light/80 bg-white/90 px-4 backdrop-blur dark:border-emerald-900/60 dark:bg-[#101c17]/90 sm:px-6">
          <div className="flex min-w-0 items-center gap-3">
            <button
              onClick={() => setMobileOpen(true)}
              aria-label="Open menu"
              className="rounded-lg border border-sage-light p-2 dark:border-emerald-800 lg:hidden"
            >
              <Menu className="h-5 w-5" />
            </button>
            <div className="min-w-0">
              <h1 className="truncate text-lg font-extrabold text-charcoal dark:text-white">{title}</h1>
              {subtitle && <p className="hidden truncate text-xs text-slate-500 dark:text-slate-400 sm:block">{subtitle}</p>}
            </div>
          </div>

          <div className="flex shrink-0 items-center gap-2">
            <button
              onClick={() => setLang(lang === 'en' ? 'te' : 'en')}
              className="inline-flex items-center gap-1 rounded-lg border border-sage-light px-2.5 py-1.5 text-xs font-bold dark:border-emerald-800"
              aria-label="Toggle language"
            >
              <Globe className="h-3.5 w-3.5 text-forest dark:text-emerald-400" />
              <span>{lang === 'en' ? 'తెలుగు' : 'EN'}</span>
            </button>
            <button
              onClick={toggleDark}
              className="rounded-lg border border-sage-light p-2 dark:border-emerald-800"
              aria-label="Toggle theme"
            >
              {dark ? <Sun className="h-4 w-4 text-amber-400" /> : <Moon className="h-4 w-4" />}
            </button>
            <div className="relative">
              <button
                onClick={() => setNotifsOpen((o) => !o)}
                className="relative rounded-lg border border-sage-light p-2 dark:border-emerald-800"
                aria-label="Notifications"
              >
                <Bell className="h-4 w-4" />
                {unread > 0 && (
                  <span className="absolute -right-1 -top-1 flex h-4 w-4 items-center justify-center rounded-full bg-amberwarm text-[10px] font-bold text-white">
                    {unread}
                  </span>
                )}
              </button>
              {notifsOpen && (
                <div className="absolute right-0 mt-2 w-80 max-w-[90vw] rounded-2xl border border-sage-light bg-white p-3 shadow-xl dark:border-emerald-900 dark:bg-[#13201b]">
                  <div className="mb-2 flex items-center justify-between px-1">
                    <span className="text-xs font-bold uppercase tracking-wide text-slate-500">Notifications</span>
                    <button onClick={() => setNotifsOpen(false)} className="text-xs text-slate-500 hover:text-charcoal">Close</button>
                  </div>
                  <div className="max-h-72 space-y-2 overflow-y-auto">
                    {notifs.length === 0 ? (
                      <p className="py-4 text-center text-xs text-slate-500">No notifications yet.</p>
                    ) : (
                      notifs.slice(0, 10).map((n) => (
                        <button
                          key={n.id}
                          onClick={() => markRead(n.id)}
                          className={`w-full rounded-xl p-2.5 text-left transition-colors ${n.is_read ? 'bg-slate-50 dark:bg-emerald-950/30' : 'bg-forest-soft dark:bg-emerald-950/80'}`}
                        >
                          <p className="text-xs font-bold text-charcoal dark:text-white">{n.title}</p>
                          <p className="mt-0.5 text-[11px] text-slate-600 dark:text-slate-300">{n.message}</p>
                        </button>
                      ))
                    )}
                  </div>
                </div>
              )}
            </div>
          </div>
        </header>

        <main className="mx-auto w-full max-w-7xl flex-1 p-4 sm:p-6 lg:p-8">{children}</main>
      </div>
    </div>
  );
};
