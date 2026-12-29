import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import { Lang, TRANSLATIONS } from '../locales/translations';
import { apiFetch, getToken, setToken, WS_BASE } from '../services/api';
import { UserProfile } from '../types';

export interface ToastItem {
  id: string;
  title: string;
  type: 'success' | 'error' | 'info';
}

interface AppContextValue {
  user: UserProfile | null;
  authLoading: boolean;
  lang: Lang;
  setLang: (l: Lang) => void;
  t: (key: string) => string;
  dark: boolean;
  toggleDark: () => void;
  login: (identifier: string, password: string) => Promise<UserProfile>;
  register: (payload: Record<string, any>) => Promise<UserProfile>;
  logout: () => Promise<void>;
  refreshUser: () => Promise<void>;
  toasts: ToastItem[];
  pushToast: (title: string, type?: ToastItem['type']) => void;
  dismissToast: (id: string) => void;
  lastWsEvent: { event: string; data: any; ts: number } | null;
  wsConnected: boolean;
  wsReconnectCount: number;
  savedFarmerSessionId: string | null;
  setSavedFarmerSessionId: (id: string | null) => void;
}

const AppContext = createContext<AppContextValue | null>(null);

export const AppProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<UserProfile | null>(null);
  const [authLoading, setAuthLoading] = useState(true);
  const [lang, setLangState] = useState<Lang>(() => (localStorage.getItem('rs_lang') === 'te' ? 'te' : 'en'));
  const [dark, setDark] = useState<boolean>(() => localStorage.getItem('rs_dark') === 'true');
  const [toasts, setToasts] = useState<ToastItem[]>([]);
  const [lastWsEvent, setLastWsEvent] = useState<{ event: string; data: any; ts: number } | null>(null);
  const [wsConnected, setWsConnected] = useState(false);
  const [wsReconnectCount, setWsReconnectCount] = useState(0);
  const [savedFarmerSessionId, setSavedFarmerSessionIdState] = useState<string | null>(() =>
    localStorage.getItem('rs_farmer_session_id')
  );

  const setSavedFarmerSessionId = useCallback((id: string | null) => {
    setSavedFarmerSessionIdState(id);
    if (id) localStorage.setItem('rs_farmer_session_id', id);
    else localStorage.removeItem('rs_farmer_session_id');
  }, []);

  useEffect(() => {
    document.documentElement.classList.toggle('dark', dark);
    localStorage.setItem('rs_dark', String(dark));
  }, [dark]);

  useEffect(() => {
    document.documentElement.lang = lang;
  }, [lang]);

  const setLang = useCallback((l: Lang) => {
    setLangState(l);
    localStorage.setItem('rs_lang', l);
  }, []);

  const t = useCallback((key: string) => TRANSLATIONS[lang][key] || TRANSLATIONS.en[key] || key, [lang]);

  const pushToast = useCallback((title: string, type: ToastItem['type'] = 'info') => {
    const id = `${Date.now()}-${Math.random().toString(36).slice(2, 6)}`;
    setToasts((prev) => [...prev.slice(-3), { id, title, type }]);
    window.setTimeout(() => setToasts((prev) => prev.filter((item) => item.id !== id)), 4500);
  }, []);

  const dismissToast = useCallback((id: string) => {
    setToasts((prev) => prev.filter((item) => item.id !== id));
  }, []);

  const refreshUser = useCallback(async () => {
    const tok = getToken();
    if (!tok) {
      setUser(null);
      setAuthLoading(false);
      return;
    }
    try {
      const me = await apiFetch<UserProfile>('/api/auth/me');
      setUser(me);
    } catch {
      setToken(null);
      setUser(null);
    } finally {
      setAuthLoading(false);
    }
  }, []);

  useEffect(() => {
    refreshUser();
  }, [refreshUser]);

  // Global dashboard WebSocket with reconnect counter for authoritative state recovery
  useEffect(() => {
    let ws: WebSocket | null = null;
    let alive = true;
    let openedOnce = false;
    let timer: number | undefined;
    const connect = () => {
      try {
        ws = new WebSocket(`${WS_BASE}/ws/dashboard`);
        ws.onopen = () => {
          setWsConnected(true);
          if (openedOnce) setWsReconnectCount((c) => c + 1);
          openedOnce = true;
        };
        ws.onmessage = (evt) => {
          try {
            const parsed = JSON.parse(evt.data);
            setLastWsEvent({ event: parsed.event, data: parsed.data, ts: Date.now() });
            if (parsed.event === 'bid_submitted' || parsed.event === 'bid_updated') {
              pushToast(
                `New offer: ₹${Number(parsed.data?.net_amount || 0).toLocaleString('en-IN')} net (${parsed.data?.auction_code || 'auction'})`,
                'info'
              );
            }
          } catch {
            // ignore malformed ws frames
          }
        };
        ws.onclose = () => {
          setWsConnected(false);
          if (alive) timer = window.setTimeout(connect, 4000);
        };
      } catch {
        setWsConnected(false);
      }
    };
    connect();
    return () => {
      alive = false;
      if (timer) window.clearTimeout(timer);
      if (ws) {
        ws.onclose = null;
        ws.onerror = null;
        if (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING) {
          ws.close();
        }
      }
    };
  }, [pushToast]);

  const login = useCallback(async (identifier: string, password: string) => {
    const res = await apiFetch<{ access_token: string; user: UserProfile }>('/api/auth/login', {
      method: 'POST',
      body: JSON.stringify({ identifier, password }),
    });
    // Clear any prior user's cached voice session ID before switching account
    localStorage.removeItem('rs_farmer_session_id');
    setSavedFarmerSessionIdState(null);
    setToken(res.access_token);
    setUser(res.user);
    return res.user;
  }, []);

  const register = useCallback(async (payload: Record<string, any>) => {
    const res = await apiFetch<{ access_token: string; user: UserProfile }>('/api/auth/register', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
    // New accounts must ALWAYS start with a completely clean session (never inherit prior user data)
    localStorage.removeItem('rs_farmer_session_id');
    setSavedFarmerSessionIdState(null);
    setToken(res.access_token);
    setUser(res.user);
    return res.user;
  }, []);

  const logout = useCallback(async () => {
    try {
      await apiFetch('/api/auth/logout', { method: 'POST' });
    } catch {
      // ignore logout network errors
    }
    localStorage.removeItem('rs_farmer_session_id');
    setSavedFarmerSessionIdState(null);
    setToken(null);
    setUser(null);
  }, []);

  return (
    <AppContext.Provider
      value={{
        user,
        authLoading,
        lang,
        setLang,
        t,
        dark,
        toggleDark: () => setDark((d) => !d),
        login,
        register,
        logout,
        refreshUser,
        toasts,
        pushToast,
        dismissToast,
        lastWsEvent,
        wsConnected,
        wsReconnectCount,
        savedFarmerSessionId,
        setSavedFarmerSessionId,
      }}
    >
      {children}
      {/* Toast viewport */}
      <div className="fixed bottom-4 right-4 z-[90] flex flex-col gap-2 max-w-sm w-full pointer-events-none px-4 sm:px-0">
        {toasts.map((toast) => (
          <div
            key={toast.id}
            role="status"
            className={`pointer-events-auto flex items-center justify-between gap-3 rounded-xl border px-4 py-3 text-sm font-medium shadow-lg backdrop-blur transition-all ${
              toast.type === 'success'
                ? 'bg-emerald-950/95 text-emerald-50 border-emerald-700'
                : toast.type === 'error'
                ? 'bg-red-950/95 text-red-50 border-red-700'
                : 'bg-charcoal/95 text-white border-sage/40'
            }`}
          >
            <span>{toast.title}</span>
            <button onClick={() => dismissToast(toast.id)} className="text-xs opacity-70 hover:opacity-100">
              ✕
            </button>
          </div>
        ))}
      </div>
    </AppContext.Provider>
  );
};

export function useApp() {
  const ctx = useContext(AppContext);
  if (!ctx) throw new Error('useApp must be used inside AppProvider');
  return ctx;
}
