import React, { useState } from 'react';
import { Link, useLocation } from 'react-router-dom';
import { Globe, Menu, X } from 'lucide-react';
import { useApp } from '../contexts/AppContext';
import { BrandLogo, Button } from './UI';

export const PublicNavbar: React.FC<{ dark?: boolean }> = () => {
  const { user, lang, setLang, t } = useApp();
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
    { label: lang === 'te' ? 'ఎలా పనిచేస్తుంది' : 'How It Works', to: '/#how-it-works' },
    { label: lang === 'te' ? 'రైతుసారథి AI' : 'RythuSaarathi AI', to: '/voice' },
    { label: lang === 'te' ? 'లైవ్ వేలాలు' : 'Live Auctions', to: '/live' },
    { label: lang === 'te' ? 'మార్కెట్ ధరలు' : 'Market Prices', to: '/market-prices' },
  ];

  const handleAnchor = (to: string) => {
    setOpen(false);
    if (to.startsWith('/#') && location.pathname === '/') {
      document.getElementById(to.slice(2))?.scrollIntoView({ behavior: 'smooth' });
    }
  };

  return (
    <header className="sticky top-0 z-40 border-b-2 border-[#D4E3C3] bg-white/95 backdrop-blur-sm">
      <div className="mx-auto flex h-16 max-w-6xl items-center justify-between gap-4 px-4 sm:px-6">
        <Link to="/" className="shrink-0" aria-label="RythuSaarathi AI home">
          <BrandLogo />
        </Link>

        <nav className="hidden items-center gap-6 md:flex" aria-label="Main navigation">
          {navLinks.map((item) => (
            <Link
              key={item.to}
              to={item.to}
              onClick={() => handleAnchor(item.to)}
              className="text-sm font-extrabold text-[#5F705D] transition-colors hover:text-[#367C39]"
            >
              {item.label}
            </Link>
          ))}
        </nav>

        <div className="hidden items-center gap-2.5 md:flex">
          <button
            onClick={() => setLang(lang === 'en' ? 'te' : 'en')}
            className="inline-flex min-h-[38px] items-center gap-1.5 rounded-xl border-2 border-[#D4E3C3] bg-[#FFF9EC] px-3 py-1.5 text-xs font-extrabold text-[#283B2A] hover:bg-[#E8F2DC]"
            aria-label="Toggle language"
          >
            <Globe className="h-3.5 w-3.5 text-[#367C39]" />
            <span>{lang === 'en' ? 'తెలుగు' : 'EN'}</span>
          </button>
          {user ? (
            <Link to={dashPath}>
              <Button size="sm">{lang === 'te' ? 'డ్యాష్‌బోర్డ్' : 'Dashboard'}</Button>
            </Link>
          ) : (
            <>
              <Link to="/login">
                <Button variant="outline" size="sm">
                  {t('navLogin')}
                </Button>
              </Link>
              <Link to="/register">
                <Button size="sm">{t('navGetStarted')}</Button>
              </Link>
            </>
          )}
        </div>

        <div className="flex items-center gap-2 md:hidden">
          <button
            onClick={() => setLang(lang === 'en' ? 'te' : 'en')}
            className="min-h-[36px] rounded-xl border-2 border-[#D4E3C3] bg-[#FFF9EC] px-2.5 py-1 text-xs font-extrabold text-[#283B2A]"
            aria-label="Toggle language"
          >
            {lang === 'en' ? 'తె' : 'EN'}
          </button>
          <button
            onClick={() => setOpen((o) => !o)}
            aria-label="Toggle menu"
            className="min-h-[36px] rounded-xl border-2 border-[#D4E3C3] p-2 text-[#283B2A]"
          >
            {open ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
          </button>
        </div>
      </div>

      {open && (
        <div className="border-t-2 border-[#D4E3C3] bg-white px-4 py-4 md:hidden">
          <div className="flex flex-col gap-2">
            {navLinks.map((item) => (
              <Link
                key={item.to}
                to={item.to}
                onClick={() => handleAnchor(item.to)}
                className="rounded-xl px-3 py-2.5 text-sm font-extrabold text-[#283B2A] hover:bg-[#E8F2DC]"
              >
                {item.label}
              </Link>
            ))}
            <div className="mt-2 grid grid-cols-2 gap-2 border-t-2 border-[#E8F2DC] pt-3">
              {user ? (
                <Link to={dashPath} className="col-span-2" onClick={() => setOpen(false)}>
                  <Button className="w-full">{lang === 'te' ? 'డ్యాష్‌బోర్డ్ తెరవండి' : 'Open Dashboard'}</Button>
                </Link>
              ) : (
                <>
                  <Link to="/login" onClick={() => setOpen(false)}>
                    <Button variant="outline" className="w-full">{lang === 'te' ? 'లాగిన్' : 'Sign In'}</Button>
                  </Link>
                  <Link to="/register" onClick={() => setOpen(false)}>
                    <Button className="w-full">{lang === 'te' ? 'ప్రారంభించండి' : 'Get Started'}</Button>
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
