import React, { useState } from 'react';
import { Link, useLocation } from 'react-router-dom';
import { Globe, Menu, Moon, Sun, X } from 'lucide-react';
import { useApp } from '../contexts/AppContext';
import { BrandLogo, Button } from './UI';

export const PublicNavbar: React.FC = () => {
  const { user, lang, setLang, t, dark, toggleDark } = useApp();
  const [open, setOpen] = useState(false);
  const location = useLocation();

  const dashPath =
    user?.role === 'admin'
      ? '/admin'
      : user?.role === 'buyer'
      ? '/buyer'
      : user?.role === 'fpo_coordinator'
      ? '/coordinator'
      : '/farmer';

  const navLinks = [
    { label: t('navHome'), to: '/' },
    { label: 'Voice Agent', to: '/voice' },
    { label: 'Live Auctions', to: '/live' },
    { label: t('navPrices'), to: '/market-prices' },
    { label: 'Buyer Portal', to: '/buyer' },
  ];

  const handleAnchor = (to: string) => {
    setOpen(false);
    if (to.startsWith('/#') && location.pathname === '/') {
      const id = to.slice(2);
      document.getElementById(id)?.scrollIntoView({ behavior: 'smooth' });
    }
  };

  return (
    <header className="sticky top-0 z-40 border-b border-sage-light/80 bg-canvas/90 backdrop-blur-md dark:border-emerald-900/60 dark:bg-[#0e1714]/90">
      <div className="mx-auto flex h-16 max-w-7xl items-center justify-between gap-4 px-4 sm:px-6 lg:px-8">
        <Link to="/" className="shrink-0" aria-label="RythuSaarathi home">
          <BrandLogo />
        </Link>

        <nav className="hidden items-center gap-6 lg:flex" aria-label="Main navigation">
          {navLinks.map((item) => (
            <Link
              key={item.to}
              to={item.to}
              onClick={() => handleAnchor(item.to)}
              className="text-sm font-semibold text-charcoal/80 transition-colors hover:text-forest dark:text-slate-200 dark:hover:text-emerald-400"
            >
              {item.label}
            </Link>
          ))}
        </nav>

        <div className="hidden items-center gap-2 lg:flex">
          <button
            onClick={() => setLang(lang === 'en' ? 'te' : 'en')}
            className="inline-flex items-center gap-1.5 rounded-lg border border-sage-light px-2.5 py-1.5 text-xs font-bold text-charcoal hover:bg-sage-light/30 dark:border-emerald-800 dark:text-slate-100"
            aria-label="Toggle language"
          >
            <Globe className="h-3.5 w-3.5 text-forest dark:text-emerald-400" />
            <span>{lang === 'en' ? 'తెలుగు' : 'EN'}</span>
          </button>
          <button
            onClick={toggleDark}
            className="rounded-lg border border-sage-light p-2 text-charcoal hover:bg-sage-light/30 dark:border-emerald-800 dark:text-slate-100"
            aria-label="Toggle theme"
          >
            {dark ? <Sun className="h-4 w-4 text-amber-400" /> : <Moon className="h-4 w-4" />}
          </button>
          {user ? (
            <Link to={dashPath}>
              <Button size="sm">Dashboard ({user.role.replace('_', ' ')})</Button>
            </Link>
          ) : (
            <>
              <Link to="/login">
                <Button variant="ghost" size="sm">
                  {t('navLogin')}
                </Button>
              </Link>
              <Link to="/register">
                <Button size="sm">{t('navGetStarted')}</Button>
              </Link>
            </>
          )}
        </div>

        <div className="flex items-center gap-2 lg:hidden">
          <button
            onClick={() => setLang(lang === 'en' ? 'te' : 'en')}
            className="rounded-lg border border-sage-light px-2 py-1 text-xs font-bold dark:border-emerald-800"
          >
            {lang === 'en' ? 'తె' : 'EN'}
          </button>
          <button
            onClick={() => setOpen((o) => !o)}
            aria-label="Toggle menu"
            className="rounded-lg border border-sage-light p-2 dark:border-emerald-800"
          >
            {open ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
          </button>
        </div>
      </div>

      {open && (
        <div className="border-t border-sage-light/60 bg-white px-4 py-4 shadow-lg dark:border-emerald-900 dark:bg-[#13201b] lg:hidden">
          <div className="flex flex-col gap-3">
            {navLinks.map((item) => (
              <Link
                key={item.to}
                to={item.to}
                onClick={() => handleAnchor(item.to)}
                className="rounded-lg px-2 py-1.5 text-sm font-semibold hover:bg-forest-soft dark:hover:bg-emerald-950"
              >
                {item.label}
              </Link>
            ))}
            <div className="mt-2 flex items-center gap-2 border-t border-sage-light/50 pt-3 dark:border-emerald-900">
              <button onClick={toggleDark} className="rounded-lg border border-sage-light p-2 dark:border-emerald-800">
                {dark ? <Sun className="h-4 w-4 text-amber-400" /> : <Moon className="h-4 w-4" />}
              </button>
              {user ? (
                <Link to={dashPath} className="flex-1" onClick={() => setOpen(false)}>
                  <Button className="w-full" size="sm">Open Dashboard</Button>
                </Link>
              ) : (
                <>
                  <Link to="/login" className="flex-1" onClick={() => setOpen(false)}>
                    <Button variant="outline" className="w-full" size="sm">{t('navLogin')}</Button>
                  </Link>
                  <Link to="/register" className="flex-1" onClick={() => setOpen(false)}>
                    <Button className="w-full" size="sm">{t('navGetStarted')}</Button>
                  </Link>
                </>
              )}
            </div>
          </div>
        </div>
      )}
    </header>
  );
};
