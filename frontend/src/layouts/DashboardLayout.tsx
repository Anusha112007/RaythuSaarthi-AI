import React, { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Bell, Globe, LogOut, Menu, Mic, Moon, Sun, X } from 'lucide-react';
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

  const voiceRoute =
    user?.role === 'fpo_coordinator'
      ? '/voice?role=fpo'
      : user?.role === 'buyer'
      ? '/voice?role=buyer'
      : '/voice';

  const voiceLabel =
    user?.role === 'fpo_coordinator'
      ? lang === 'te' ? 'FPO రైతుసారథి' : 'FPO RythuSaarathi'
      : user?.role === 'buyer'
      ? lang === 'te' ? 'బయ్యర్ రైతుసారథి' : 'Buyer RythuSaarathi'
      : lang === 'te'
      ? 'రైతుసారథితో మాట్లాడండి'
      : 'Talk to RythuSaarathi';

  const sidebarContent = (
    <div className="flex h-full flex-col bg-white text-[#283B2A] dark:bg-[#19281e] dark:text-slate-100">
      <div className="flex h-16 items-center justify-between border-b-2 border-[#D4E3C3] px-4 dark:border-[#2e4434]">
        <Link to="/" onClick={() => setMobileOpen(false)}>
          <BrandLogo />
        </Link>
        <button className="rounded-xl p-1.5 text-[#5F705D] hover:bg-[#FFF9EC] lg:hidden" onClick={() => setMobileOpen(false)} aria-label="Close sidebar">
          <X className="h-5 w-5" />
        </button>
      </div>

      {/* Prominent Contextual RythuBot Voice Agent CTA */}
      {user?.role !== 'admin' && (
        <div className="px-3 pt-4">
          <Link
            to={voiceRoute}
            onClick={() => setMobileOpen(false)}
            className="flex items-center justify-center gap-2 rounded-2xl border-b-[4px] border-[#5A9532] bg-[#76B947] px-3 py-3 text-xs font-extrabold uppercase tracking-wide text-white transition hover:brightness-105 active:translate-y-[2px] active:border-b-[2px]"
          >
            <Mic className="h-4 w-4" />
            <span className={lang === 'te' && user?.role === 'farmer' ? 'telugu-text normal-case' : ''}>{voiceLabel}</span>
          </Link>
        </div>
      )}

      <nav className="flex-1 space-y-1.5 overflow-y-auto px-3 py-4" aria-label="Dashboard menu">
        {navItems.map((item) => {
          const active = item.id === activeTab;
          return (
            <button
              key={item.id}
              onClick={() => {
                onSelectTab(item.id);
                setMobileOpen(false);
              }}
              className={`flex min-h-[44px] w-full items-center justify-between rounded-2xl border-2 px-3.5 py-2 text-[13px] font-extrabold transition-all ${
                active
                  ? 'border-[#76B947] bg-[#E8F2DC] text-[#367C39] dark:border-[#76B947] dark:bg-emerald-950/60 dark:text-[#A5DC6E]'
                  : 'border-transparent text-[#5F705D] hover:bg-[#FFF9EC] hover:text-[#283B2A] dark:text-slate-300 dark:hover:bg-white/[0.06]'
              }`}
            >
              <span className="flex min-w-0 items-center gap-3">
                <span className={`shrink-0 ${active ? 'text-[#367C39]' : 'text-[#93A68D]'}`}>{item.icon}</span>
                <span className="truncate">{item.label}</span>
              </span>
              {item.badge !== undefined && item.badge > 0 && (
                <span className={`ml-2 rounded-full px-2 py-0.5 text-[10px] font-extrabold tabular-nums ${active ? 'bg-[#367C39] text-white' : 'bg-[#F4C95D] text-[#283B2A]'}`}>
                  {item.badge}
                </span>
              )}
            </button>
          );
        })}
      </nav>

      <div className="border-t-2 border-[#D4E3C3] p-4 dark:border-[#2e4434]">
        <div className="mb-3 rounded-2xl border-2 border-[#D4E3C3] bg-[#FFF9EC] p-3 dark:border-[#2e4434] dark:bg-[#16231a]">
          <p className="truncate text-sm font-extrabold text-[#283B2A] dark:text-white">{user?.full_name}</p>
          <p className="mt-0.5 text-[11px] font-bold capitalize text-[#367C39] dark:text-[#A5DC6E]">
            {user?.role.replace('_', ' ')} {user?.is_demo ? '• Demo' : ''}
          </p>
        </div>
        <button
          onClick={handleLogout}
          className="flex min-h-[40px] w-full items-center justify-center gap-2 rounded-2xl border-2 border-[#D4E3C3] border-b-[4px] bg-white px-3 py-2 text-xs font-extrabold uppercase tracking-wide text-[#D9534F] transition hover:bg-[#FDECEC] active:translate-y-[2px] active:border-b-2 dark:border-red-900/60 dark:bg-transparent"
        >
          <LogOut className="h-4 w-4" /> {lang === 'te' ? 'లాగ్ అవుట్' : 'Sign Out'}
        </button>
      </div>
    </div>
  );

  return (
    <div className="flex min-h-screen bg-[#FFF9EC] text-[#283B2A] dark:bg-[#16231a] dark:text-slate-100">
      {/* Desktop Bright White Sidebar */}
      <aside className="sticky top-0 hidden h-screen w-64 shrink-0 border-r-2 border-[#D4E3C3] dark:border-[#2e4434] lg:block">
        {sidebarContent}
      </aside>

      {/* Mobile drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div className="fixed inset-0 bg-[#15251F]/40 backdrop-blur-[2px]" onClick={() => setMobileOpen(false)} />
          <aside className="relative z-10 h-full w-72 max-w-[85vw] border-r-2 border-[#D4E3C3] shadow-2xl">
            {sidebarContent}
          </aside>
        </div>
      )}

      {/* Main content area */}
      <div className="flex min-w-0 flex-1 flex-col pb-20 lg:pb-0">
        <header className="sticky top-0 z-30 flex h-16 items-center justify-between gap-4 border-b-2 border-[#D4E3C3] bg-white px-4 dark:border-[#2e4434] dark:bg-[#19281e] sm:px-6">
          <div className="flex min-w-0 items-center gap-3">
            <button
              onClick={() => setMobileOpen(true)}
              aria-label="Open menu"
              className="rounded-xl border-2 border-[#D4E3C3] bg-white p-2 text-[#283B2A] dark:border-[#395540] dark:bg-transparent dark:text-white lg:hidden"
            >
              <Menu className="h-5 w-5" />
            </button>
            <div className="min-w-0">
              <h1 className="truncate font-display text-lg font-bold tracking-tight text-[#283B2A] dark:text-white">{title}</h1>
              {subtitle && <p className="hidden truncate text-xs font-semibold text-[#5F705D] dark:text-slate-400 sm:block">{subtitle}</p>}
            </div>
          </div>

          <div className="flex shrink-0 items-center gap-2">
            {user?.role !== 'admin' && (
              <Link
                to={voiceRoute}
                className="hidden items-center gap-1.5 rounded-2xl border-2 border-[#76B947] bg-[#E8F2DC] px-3 py-1.5 text-xs font-extrabold text-[#367C39] transition hover:bg-[#76B947] hover:text-white sm:inline-flex"
              >
                <Mic className="h-3.5 w-3.5" /> <span className={lang === 'te' ? 'telugu-text' : ''}>{lang === 'te' ? 'రైతుసారథి వాయిస్' : 'RythuSaarathi Voice'}</span>
              </Link>
            )}
            <button
              onClick={() => setLang(lang === 'en' ? 'te' : 'en')}
              className="inline-flex min-h-[38px] items-center gap-1 rounded-2xl border-2 border-[#D4E3C3] bg-[#FFF9EC] px-3 py-1.5 text-xs font-extrabold text-[#283B2A] hover:bg-[#E8F2DC] dark:border-[#395540] dark:bg-transparent dark:text-white"
              aria-label="Toggle language"
            >
              <Globe className="h-3.5 w-3.5 text-[#367C39]" />
              <span>{lang === 'en' ? 'తెలుగు' : 'EN'}</span>
            </button>
            <button
              onClick={toggleDark}
              className="min-h-[38px] rounded-2xl border-2 border-[#D4E3C3] bg-white p-2 text-[#283B2A] hover:bg-[#FFF9EC] dark:border-[#395540] dark:bg-transparent dark:text-white"
              aria-label="Toggle theme"
            >
              {dark ? <Sun className="h-4 w-4 text-[#F4C95D]" /> : <Moon className="h-4 w-4 text-[#5F705D]" />}
            </button>
            <div className="relative">
              <button
                onClick={() => setNotifsOpen((o) => !o)}
                className="relative min-h-[38px] rounded-2xl border-2 border-[#D4E3C3] bg-white p-2 text-[#283B2A] hover:bg-[#FFF9EC] dark:border-[#395540] dark:bg-transparent dark:text-white"
                aria-label="Notifications"
              >
                <Bell className="h-4 w-4" />
                {unread > 0 && (
                  <span className="absolute -right-1 -top-1 flex h-4 w-4 items-center justify-center rounded-full bg-[#E88B59] text-[10px] font-extrabold text-white">
                    {unread}
                  </span>
                )}
              </button>
              {notifsOpen && (
                <div className="absolute right-0 mt-2 w-80 max-w-[90vw] rounded-2xl border-2 border-[#D4E3C3] bg-white p-3 shadow-tactile dark:border-[#2e4434] dark:bg-[#19281e]">
                  <div className="mb-2 flex items-center justify-between px-1">
                    <span className="text-[11px] font-extrabold uppercase tracking-wider text-[#5F705D]">{lang === 'te' ? 'నోటిఫికేషన్లు' : 'Notifications'}</span>
                    <button onClick={() => setNotifsOpen(false)} className="text-xs font-bold text-[#367C39] hover:underline">{lang === 'te' ? 'మూసివేయండి' : 'Close'}</button>
                  </div>
                  <div className="max-h-72 space-y-2 overflow-y-auto">
                    {notifs.length === 0 ? (
                      <p className="py-4 text-center text-xs font-semibold text-[#5F705D]">{lang === 'te' ? 'ఇంకా నోటిఫికేషన్లు లేవు.' : 'No notifications yet.'}</p>
                    ) : (
                      notifs.slice(0, 10).map((n) => (
                        <button
                          key={n.id}
                          onClick={() => markRead(n.id)}
                          className={`w-full rounded-xl border-2 p-2.5 text-left transition-colors ${n.is_read ? 'border-transparent bg-[#FFF9EC] dark:bg-emerald-950/30' : 'border-[#76B947] bg-[#E8F2DC] dark:bg-emerald-950/80'}`}
                        >
                          <p className="text-xs font-extrabold text-[#283B2A] dark:text-white">{n.title}</p>
                          <p className="mt-0.5 text-[11px] font-semibold text-[#5F705D] dark:text-slate-300">{n.message}</p>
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

      {/* Mobile Bottom Navigation Bar */}
      <nav
        aria-label="Mobile quick navigation"
        className="fixed bottom-0 left-0 right-0 z-30 flex items-center justify-around gap-1 border-t-2 border-[#D4E3C3] bg-white px-2 py-1.5 dark:border-[#2e4434] dark:bg-[#19281e] lg:hidden"
      >
        {navItems.slice(0, 4).map((item) => {
          const active = item.id === activeTab;
          return (
            <button
              key={item.id}
              onClick={() => onSelectTab(item.id)}
              className={`flex min-h-[44px] flex-1 flex-col items-center justify-center gap-0.5 rounded-2xl border-2 px-1 text-[10px] font-extrabold transition ${
                active
                  ? 'border-[#76B947] bg-[#E8F2DC] text-[#367C39]'
                  : 'border-transparent text-[#5F705D] dark:text-slate-400'
              }`}
            >
              <span>{item.icon}</span>
              <span className="max-w-[70px] truncate">{item.label}</span>
            </button>
          );
        })}
        {user?.role !== 'admin' && (
          <Link
            to={voiceRoute}
            className="flex min-h-[44px] flex-1 flex-col items-center justify-center gap-0.5 rounded-2xl border-b-[3px] border-[#5A9532] bg-[#76B947] px-1 text-[10px] font-extrabold text-white"
          >
            <Mic className="h-4 w-4" />
            <span className={lang === 'te' ? 'telugu-text' : ''}>{lang === 'te' ? 'రైతుసారథి' : 'RythuSaarathi'}</span>
          </Link>
        )}
      </nav>
    </div>
  );
};
