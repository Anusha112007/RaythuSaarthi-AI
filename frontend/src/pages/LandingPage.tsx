import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { motion } from 'framer-motion';
import {
  Activity,
  ArrowRight,
  CheckCircle2,
  FileCheck2,
  Mic,
  ShieldCheck,
  Users,
} from 'lucide-react';
import { PublicNavbar } from '../components/PublicNavbar';
import { VoiceOrb } from '../components/VoiceOrb';
import { BrandLogo, Button } from '../components/UI';
import { useApp } from '../contexts/AppContext';
import { apiFetch } from '../services/api';

export const LandingPage: React.FC = () => {
  const { lang } = useApp();
  const [sysStatus, setSysStatus] = useState<any>(null);

  useEffect(() => {
    apiFetch('/api/system/status').then(setSysStatus).catch(() => {});
  }, []);

  const sttMode = sysStatus?.integrations?.stt?.engine;
  const ttsMode = sysStatus?.integrations?.tts?.engine;
  const llmMode = sysStatus?.integrations?.gemini?.mode;
  const livekitMode = sysStatus?.integrations?.livekit?.mode;

  return (
    <div className="min-h-screen bg-[#f7f4ec] text-charcoal dark:bg-[#0b1411] dark:text-slate-100">
      <PublicNavbar />

      {/* VOICE-FIRST HERO */}
      <section className="relative overflow-hidden border-b border-[#dfd9c8] bg-[radial-gradient(circle_at_70%_35%,rgba(22,101,52,0.12),transparent_55%),linear-gradient(180deg,#faf7f0_0%,#f1efe5_100%)] dark:border-emerald-950 dark:bg-[radial-gradient(circle_at_70%_35%,rgba(22,163,74,0.16),transparent_55%),linear-gradient(180deg,#0c1713_0%,#09120f_100%)]">
        <div className="mx-auto grid max-w-7xl items-center gap-12 px-4 py-16 sm:px-6 md:py-24 lg:grid-cols-12 lg:px-8">
          <motion.div
            initial={{ opacity: 0, y: 16 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.45 }}
            className="lg:col-span-7"
          >
            <p className="inline-flex items-center gap-2 rounded-full border border-forest/25 bg-forest/10 px-3.5 py-1 text-xs font-bold tracking-wide text-forest dark:border-emerald-700/60 dark:bg-emerald-950/70 dark:text-emerald-300">
              <span className="h-2 w-2 rounded-full bg-forest dark:bg-emerald-400" />
              RythuBid AI • One Farmer. One Call. Many Buyers.
            </p>

            <h1 className="mt-6 text-4xl font-extrabold leading-[1.08] tracking-tight text-[#12261e] dark:text-white sm:text-6xl">
              {lang === 'te' ? (
                <span className="telugu-text">మీ గొంతుతోనే మీ పంటను అమ్మండి.</span>
              ) : (
                'Sell Your Harvest Through Your Voice.'
              )}
            </h1>

            <p className="mt-5 max-w-xl text-base leading-relaxed text-[#3a4f46] dark:text-slate-300 sm:text-lg">
              {lang === 'te'
                ? 'తెలుగులో సహజంగా మాట్లాడండి. RythuBid AI మీ పంట వివరాలను అర్థం చేసుకుని, 3 ధృవీకరించబడిన కొనుగోలుదారుల నుండి పోటీ ధరలను తెప్పించి, 3-వే కాన్ఫరెన్స్ కాల్ ద్వారా ఒప్పందాన్ని నిర్ధారిస్తుంది.'
                : 'An intelligent Telugu & English AI voice broker that speaks with farmers, negotiates with multiple verified buyers simultaneously, runs a real 3-way audio confirmation room, and issues conditional deal tokens.'}
            </p>

            <div className="mt-9 flex flex-col gap-3.5 sm:flex-row sm:items-center">
              <Link to="/voice">
                <Button size="lg" className="w-full px-7 py-4 text-base sm:w-auto">
                  <Mic className="h-5 w-5" />
                  Start AI Voice Conversation
                  <ArrowRight className="h-4 w-4" />
                </Button>
              </Link>
              <Link to="/live">
                <Button size="lg" variant="outline" className="w-full border-forest/40 px-6 py-4 text-base sm:w-auto">
                  <Activity className="h-4 w-4 text-forest dark:text-emerald-400" />
                  Open Live Auction Dashboard
                </Button>
              </Link>
            </div>

            {/* Honest real-time integration status pills */}
            <div className="mt-7 flex flex-wrap gap-2 text-[11px] font-semibold">
              <span className="rounded-full border border-[#d6d0be] bg-white/80 px-3 py-1 text-charcoal dark:border-emerald-900 dark:bg-[#13201b] dark:text-slate-200">
                LLM: <strong className={llmMode === 'live' ? 'text-forest dark:text-emerald-400' : 'text-amberwarm'}>{llmMode === 'live' ? 'Gemini Tool-Calling Live' : 'Key Missing'}</strong>
              </span>
              <span className="rounded-full border border-[#d6d0be] bg-white/80 px-3 py-1 text-charcoal dark:border-emerald-900 dark:bg-[#13201b] dark:text-slate-200">
                STT/TTS: <strong className="text-forest dark:text-emerald-400">{sttMode || 'loading'} / {ttsMode || 'loading'}</strong>
              </span>
              <span className="rounded-full border border-[#d6d0be] bg-white/80 px-3 py-1 text-charcoal dark:border-emerald-900 dark:bg-[#13201b] dark:text-slate-200">
                3-Way Audio: <strong className={livekitMode === 'live' ? 'text-forest dark:text-emerald-400' : 'text-amberwarm'}>{livekitMode === 'live' ? 'LiveKit WebRTC Live' : 'Key Missing'}</strong>
              </span>
            </div>
          </motion.div>

          {/* Central Animated AI Voice Orb */}
          <motion.div
            initial={{ opacity: 0, scale: 0.94 }}
            animate={{ opacity: 1, scale: 1 }}
            transition={{ duration: 0.5, delay: 0.1 }}
            className="flex flex-col items-center justify-center lg:col-span-5"
          >
            <Link to="/voice" className="group flex flex-col items-center">
              <VoiceOrb stage="idle" size="lg" interactive />
              <p className="mt-6 text-center text-sm font-bold text-forest transition-transform group-hover:translate-y-0.5 dark:text-emerald-300">
                Tap orb to speak in Telugu or English →
              </p>
              <p className="mt-1 text-center text-xs text-slate-600 dark:text-slate-400 telugu-text">
                “నమస్కారం! నా దగ్గర 20 క్వింటాళ్ల తేజ మిర్చి ఉంది.”
              </p>
            </Link>
          </motion.div>
        </div>
      </section>

      {/* CORE VOICE BROKER FLOW — Minimal, clean, zero clutter */}
      <section className="mx-auto max-w-7xl px-4 py-16 sm:px-6 lg:px-8">
        <div className="max-w-2xl">
          <p className="text-xs font-extrabold uppercase tracking-wider text-amberwarm">The farmer speaks. The AI understands. Buyers compete. The farmer decides.</p>
          <h2 className="mt-2 text-3xl font-extrabold tracking-tight text-[#12261e] dark:text-white">
            How the 3-Way Voice Auction Works
          </h2>
        </div>

        <div className="mt-10 grid gap-5 md:grid-cols-4">
          {[
            { icon: Mic, step: '01', title: 'Natural Telugu Call', desc: 'Farmer speaks crop, variety, quantity, location, quality & expected price. AI remembers context and confirms every number.' },
            { icon: Users, step: '02', title: '3 Independent Buyers', desc: 'Backend automatically matches 3 verified buyers. Each negotiates independently via its own voice session.' },
            { icon: ShieldCheck, step: '03', title: 'Real Net Ranking', desc: 'Deterministic Python math ranks offers by Gross − Transport − Deductions. AI negotiates & speaks the best offer aloud.' },
            { icon: FileCheck2, step: '04', title: '3-Way Audio Room & Token', desc: 'Farmer, selected buyer & AI broker join a shared LiveKit audio room to confirm terms and generate a Conditional Deal Token.' },
          ].map((item) => {
            const Icon = item.icon;
            return (
              <div key={item.step} className="rounded-3xl border border-[#dfd9c8] bg-white p-6 dark:border-emerald-900/60 dark:bg-[#111d18]">
                <div className="flex items-center justify-between">
                  <span className="flex h-10 w-10 items-center justify-center rounded-2xl bg-forest/10 text-forest dark:bg-emerald-950 dark:text-emerald-300">
                    <Icon className="h-5 w-5" />
                  </span>
                  <span className="text-xs font-extrabold tracking-widest text-amberwarm">{item.step}</span>
                </div>
                <h3 className="mt-5 text-base font-extrabold text-[#12261e] dark:text-white">{item.title}</h3>
                <p className="mt-2 text-sm leading-relaxed text-[#465b52] dark:text-slate-300">{item.desc}</p>
              </div>
            );
          })}
        </div>

        {/* Direct workspace links */}
        <div className="mt-12 grid gap-4 rounded-3xl border border-[#dfd9c8] bg-[#12261e] p-6 text-white sm:p-8 lg:grid-cols-12 lg:items-center dark:border-emerald-900">
          <div className="lg:col-span-7">
            <h3 className="text-2xl font-extrabold">Test the Full 3-Party Workflow Right Now</h3>
            <p className="mt-2 text-sm text-emerald-100/80">
              Open the Farmer Voice Studio in one tab, open 3 independent Buyer Voice tabs from the Live Auction Dashboard, then join the shared LiveKit 3-way audio confirmation room.
            </p>
            <div className="mt-4 flex flex-wrap gap-3 text-xs text-emerald-200">
              <span className="inline-flex items-center gap-1.5"><CheckCircle2 className="h-4 w-4" /> Real Mic Audio STT</span>
              <span className="inline-flex items-center gap-1.5"><CheckCircle2 className="h-4 w-4" /> 16 Backend Tool Calls</span>
              <span className="inline-flex items-center gap-1.5"><CheckCircle2 className="h-4 w-4" /> LiveKit WebRTC Audio</span>
            </div>
          </div>
          <div className="flex flex-col gap-3 sm:flex-row lg:col-span-5 lg:justify-end">
            <Link to="/voice"><Button variant="amber" size="lg" className="w-full sm:w-auto">Start Voice Broker</Button></Link>
            <Link to="/live"><Button variant="outline" size="lg" className="w-full border-white/30 text-white hover:bg-white/10 sm:w-auto">Live Auction Feed</Button></Link>
          </div>
        </div>
      </section>

      <footer className="border-t border-[#dfd9c8] bg-[#12261e] py-8 text-slate-300 dark:border-emerald-950">
        <div className="mx-auto flex max-w-7xl flex-col justify-between gap-4 px-4 sm:flex-row sm:items-center sm:px-6 lg:px-8">
          <div>
            <div className="brightness-150"><BrandLogo /></div>
            <p className="mt-1.5 text-xs text-emerald-200/70">One Farmer. One Call. Many Buyers. • Demo records are explicitly labelled.</p>
          </div>
          <div className="flex flex-wrap gap-5 text-xs font-semibold">
            <Link to="/voice" className="hover:text-white">Voice Agent</Link>
            <Link to="/live" className="hover:text-white">Live Auctions</Link>
            <Link to="/buyer" className="hover:text-white">Buyer Portal</Link>
            <Link to="/admin" className="hover:text-white">Admin</Link>
            <Link to="/market-prices" className="hover:text-white">Market Prices</Link>
          </div>
        </div>
      </footer>
    </div>
  );
};
