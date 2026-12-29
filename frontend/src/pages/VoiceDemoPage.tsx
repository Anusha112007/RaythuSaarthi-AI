import React, { useEffect, useRef, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  Mic,
  MicOff,
  PhoneOff,
  Send,
  Sparkles,
  Volume2,
} from 'lucide-react';
import { PublicNavbar } from '../components/PublicNavbar';
import { Button, Card, StatusBadge } from '../components/UI';
import { useApp } from '../contexts/AppContext';
import { apiFetch, formatINR } from '../services/api';

interface Msg {
  speaker: 'ai' | 'user';
  text: string;
  mode?: string;
}

export const VoiceDemoPage: React.FC = () => {
  const { pushToast, user } = useApp();
  const [language, setLanguage] = useState<'te' | 'en'>('te');
  const [agentRole, setAgentRole] = useState<'farmer' | 'buyer' | 'deal'>('farmer');
  const [active, setActive] = useState(false);
  const [listening, setListening] = useState(false);
  const [speaking, setSpeaking] = useState(false);
  const [mode, setMode] = useState<string>('simulation');
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [messages, setMessages] = useState<Msg[]>([]);
  const [inputText, setInputText] = useState('');
  const [extracted, setExtracted] = useState<Record<string, any>>({});
  const [readyToConfirm, setReadyToConfirm] = useState(false);
  const [createdAuction, setCreatedAuction] = useState<any>(null);
  const [sending, setSending] = useState(false);
  const recognitionRef = useRef<any>(null);
  const transcriptEndRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    transcriptEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages.length]);

  useEffect(() => {
    if (active) {
      endSession();
      setMessages([]);
      setSessionId(null);
      setExtracted({});
      setReadyToConfirm(false);
      setCreatedAuction(null);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [language, agentRole]);

  useEffect(() => {
    apiFetch('/api/system/status')
      .then((res) => {
        if (res.integrations?.gemini?.mode === 'live') setMode('live_gemini');
      })
      .catch(() => {});
    return () => {
      recognitionRef.current?.stop?.();
      window.speechSynthesis?.cancel?.();
    };
  }, []);

  const speakText = (text: string) => {
    if (!('speechSynthesis' in window)) return;
    window.speechSynthesis.cancel();
    const utter = new SpeechSynthesisUtterance(text);
    utter.lang = language === 'te' ? 'te-IN' : 'en-IN';
    utter.onstart = () => setSpeaking(true);
    utter.onend = () => setSpeaking(false);
    utter.onerror = () => setSpeaking(false);
    window.speechSynthesis.speak(utter);
  };

  const startSession = async () => {
    setActive(true);
    setCreatedAuction(null);
    setExtracted({});
    setReadyToConfirm(false);
    const greet =
      language === 'te'
        ? 'నమస్కారం! నేను రైతుసారథి AI అసిస్టెంట్‌ని. మీరు ఏ పంటను (ఉదా: 20 క్వింటాళ్ల తేజ మిర్చి, తెనాలి) అమ్మాలనుకుంటున్నారు?'
        : 'Hello! I am the RythuSaarathi AI voice assistant. Which crop, quantity, and village would you like to sell today?';
    setMessages([{ speaker: 'ai', text: greet, mode }]);
    try {
      const tok = await apiFetch('/api/voice/token', {
        method: 'POST',
        body: JSON.stringify({ agent_role: agentRole, language }),
      });
      setSessionId(tok.session_id);
      if (tok.mode === 'live') pushToast('LiveKit room token generated', 'info');
    } catch {
      // keep local browser demo active even if backend token fails
    }
    speakText(greet);
  };

  const endSession = () => {
    setActive(false);
    setListening(false);
    recognitionRef.current?.stop?.();
    window.speechSynthesis?.cancel?.();
    setSpeaking(false);
  };

  const sendTurn = async (text: string) => {
    const clean = text.trim();
    if (!clean || sending) return;
    setMessages((prev) => [...prev, { speaker: 'user', text: clean }]);
    setInputText('');
    setSending(true);
    try {
      const res = await apiFetch('/api/voice/demo/turn', {
        method: 'POST',
        body: JSON.stringify({
          session_id: sessionId,
          agent_role: agentRole,
          language,
          message: clean,
          context: extracted,
        }),
      });
      setSessionId(res.session_id);
      setMode(res.mode);
      setExtracted(res.extracted || {});
      setReadyToConfirm(Boolean(res.ready_to_confirm));
      setMessages((prev) => [...prev, { speaker: 'ai', text: res.reply, mode: res.mode }]);
      speakText(res.reply);
    } catch (e: any) {
      pushToast(e.message || 'Voice turn failed', 'error');
    } finally {
      setSending(false);
    }
  };

  const toggleMic = () => {
    const SpeechRec = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
    if (!SpeechRec) {
      pushToast('Browser speech recognition is unavailable here. Please type your Telugu/English message below.', 'info');
      return;
    }
    if (listening) {
      recognitionRef.current?.stop();
      setListening(false);
      return;
    }
    try {
      const rec = new SpeechRec();
      rec.lang = language === 'te' ? 'te-IN' : 'en-IN';
      rec.interimResults = false;
      rec.onresult = (evt: any) => {
        const transcript = evt.results?.[0]?.[0]?.transcript || '';
        if (transcript) sendTurn(transcript);
      };
      rec.onerror = () => {
        setListening(false);
        pushToast('Microphone permission denied or unavailable. You can type instead.', 'error');
      };
      rec.onend = () => setListening(false);
      recognitionRef.current = rec;
      rec.start();
      setListening(true);
    } catch {
      pushToast('Could not access microphone.', 'error');
    }
  };

  const confirmAndMatch = async () => {
    if (!user || user.role !== 'farmer') {
      pushToast(
        user
          ? 'Preview match shown (sign in as a Farmer to create a real auction).'
          : 'Demo preview created! Sign in as a Farmer to persist live auctions.',
        'info'
      );
      setCreatedAuction({
        auction_code: 'PREVIEW-SIM',
        quantity_kg: extracted.quantity_kg || 2000,
        matched_buyers: [
          { name: 'Sri Lakshmi Spices Exports', score: 94.5 },
          { name: 'Deccan Chilli Traders', score: 89.2 },
          { name: 'Amaravati Agro Foods', score: 96.0 },
        ],
        preview: true,
      });
      return;
    }
    try {
      const res = await apiFetch('/api/voice/tools/create-lot', {
        method: 'POST',
        body: JSON.stringify({
          crop_slug: extracted.crop_slug || 'chilli',
          variety_name: extracted.variety_name || 'Teja (S17)',
          input_quantity: extracted.input_quantity || 20,
          input_unit: extracted.input_unit || 'quintal',
          village: extracted.village || 'Tenali',
          district: extracted.district || 'Guntur',
          expected_price_per_kg: extracted.expected_price_per_kg || null,
        }),
      });
      setCreatedAuction(res);
      pushToast(`Auction ${res.auction_code} created & ${res.matched_buyers_count} buyers matched!`, 'success');
    } catch (e: any) {
      pushToast(e.message || 'Could not create auction', 'error');
    }
  };

  const samplePrompts =
    language === 'te'
      ? ['నా దగ్గర 20 క్వింటాళ్ల తేజ మిర్చి ఉంది', 'తెనాలి, గుంటూరు జిల్లా', 'కిలోకు ₹162 ఆశిస్తున్నాను']
      : ['I have 20 quintals of Teja chilli', 'Tenali, Guntur district', 'Expecting 162 per kg'];

  return (
    <div className="min-h-screen bg-canvas dark:bg-[#0e1714]">
      <PublicNavbar />
      <main className="mx-auto max-w-6xl px-4 py-8 sm:px-6 lg:px-8">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <h1 className="text-3xl font-extrabold text-charcoal dark:text-white">Browser AI Voice Demo</h1>
            <p className="mt-1 text-sm text-slate-600 dark:text-slate-300">
              Test the Telugu & English auction intake connected to the RythuSaarathi backend.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <select
              value={language}
              onChange={(e) => setLanguage(e.target.value as 'te' | 'en')}
              className="rounded-xl border border-sage-light bg-white px-3 py-2 text-xs font-bold dark:border-emerald-800 dark:bg-[#13201b]"
            >
              <option value="te">తెలుగు (te-IN)</option>
              <option value="en">English (en-IN)</option>
            </select>
            <select
              value={agentRole}
              onChange={(e) => setAgentRole(e.target.value as any)}
              className="rounded-xl border border-sage-light bg-white px-3 py-2 text-xs font-bold dark:border-emerald-800 dark:bg-[#13201b]"
            >
              <option value="farmer">Farmer Voice Agent</option>
              <option value="buyer">Buyer Voice Agent</option>
              <option value="deal">Deal Confirmation Agent</option>
            </select>
          </div>
        </div>

        {/* Honest mode banner */}
        <div className="mt-4 flex items-center gap-3 rounded-2xl border border-amber-300 bg-amber-50 p-3.5 text-xs text-amber-900 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-200">
          <AlertTriangle className="h-4 w-4 shrink-0" />
          <span>
            <strong>Browser Demo Mode ({mode === 'live_gemini' ? 'Live Gemini LLM' : 'Deterministic Simulation'}):</strong> This runs in your browser — it is <strong>NOT</strong> placing a real telephone call over Exotel/Plivo.
          </span>
        </div>

        <div className="mt-6 grid gap-6 lg:grid-cols-12">
          {/* Voice console */}
          <Card className="flex flex-col lg:col-span-7">
            <div className="flex items-center justify-between border-b border-sage-light/60 pb-4 dark:border-emerald-900">
              <div className="flex items-center gap-3">
                <div className={`flex h-11 w-11 items-center justify-center rounded-2xl ${active ? 'bg-forest text-white' : 'bg-sage-light/50 text-charcoal'}`}>
                  <Sparkles className="h-5 w-5" />
                </div>
                <div>
                  <p className="text-sm font-bold text-charcoal dark:text-white">
                    {active ? (speaking ? 'AI Speaking...' : listening ? 'Listening...' : 'Session Active') : 'Ready to Start'}
                  </p>
                  <p className="text-xs text-slate-500">Agent: {agentRole} • {language === 'te' ? 'Telugu' : 'English'}</p>
                </div>
              </div>
              {active ? (
                <Button variant="danger" size="sm" onClick={endSession}><PhoneOff className="h-4 w-4" /> End</Button>
              ) : (
                <Button size="sm" onClick={startSession}><Mic className="h-4 w-4" /> Start Session</Button>
              )}
            </div>

            {/* Waveform */}
            <div className="my-4 flex h-12 items-center justify-center gap-1 rounded-xl bg-canvas px-4 dark:bg-[#0e1714]">
              {Array.from({ length: 24 }).map((_, i) => (
                <span
                  key={i}
                  className={`w-1 rounded-full transition-all duration-150 ${
                    speaking || listening ? 'animate-pulse bg-forest dark:bg-emerald-400' : 'bg-sage-light dark:bg-emerald-900'
                  }`}
                  style={{ height: speaking || listening ? `${12 + ((i * 7) % 28)}px` : '6px' }}
                />
              ))}
            </div>

            {/* Transcript */}
            <div className="h-64 space-y-3 overflow-y-auto rounded-xl border border-sage-light/60 bg-canvas p-4 dark:border-emerald-900 dark:bg-[#0e1714]">
              {messages.length === 0 ? (
                <p className="py-16 text-center text-sm text-slate-500">Click “Start Session” to begin the AI voice conversation.</p>
              ) : (
                messages.map((m, i) => (
                  <div key={i} className={`flex ${m.speaker === 'user' ? 'justify-end' : 'justify-start'}`}>
                    <div
                      className={`max-w-[85%] rounded-2xl px-4 py-2.5 text-sm leading-relaxed telugu-text ${
                        m.speaker === 'user'
                          ? 'bg-forest text-white'
                          : 'border border-sage-light bg-white text-charcoal dark:border-emerald-800 dark:bg-[#13201b] dark:text-slate-100'
                      }`}
                    >
                      <div className="mb-0.5 flex items-center gap-1.5 text-[10px] font-bold uppercase opacity-70">
                        {m.speaker === 'ai' ? <><Volume2 className="h-3 w-3" /> RythuSaarathi AI</> : 'You'}
                      </div>
                      {m.text}
                    </div>
                  </div>
                ))
              )}
              <div ref={transcriptEndRef} />
            </div>

            {active && (
              <>
                <div className="mt-3 flex flex-wrap gap-1.5">
                  {samplePrompts.map((sp) => (
                    <button
                      key={sp}
                      onClick={() => sendTurn(sp)}
                      className="rounded-full border border-sage-light bg-forest-soft/60 px-3 py-1 text-[11px] font-semibold text-forest hover:bg-emerald-100 telugu-text dark:border-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300"
                    >
                      {sp}
                    </button>
                  ))}
                </div>
                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    sendTurn(inputText);
                  }}
                  className="mt-3 flex items-center gap-2"
                >
                  <button
                    type="button"
                    onClick={toggleMic}
                    aria-label="Toggle microphone"
                    className={`rounded-xl p-2.5 border ${listening ? 'border-red-500 bg-red-50 text-red-600' : 'border-sage-light bg-white text-forest dark:border-emerald-800 dark:bg-[#0e1714]'}`}
                  >
                    {listening ? <MicOff className="h-5 w-5" /> : <Mic className="h-5 w-5" />}
                  </button>
                  <input
                    value={inputText}
                    onChange={(e) => setInputText(e.target.value)}
                    placeholder={language === 'te' ? 'తెలుగు లేదా ఇంగ్లీష్‌లో టైప్ చేయండి...' : 'Speak or type your message...'}
                    className="flex-1 rounded-xl border border-sage-light px-3.5 py-2.5 text-sm dark:border-emerald-800 dark:bg-[#0e1714]"
                  />
                  <Button type="submit" disabled={sending || !inputText.trim()}>
                    <Send className="h-4 w-4" />
                  </Button>
                </form>
              </>
            )}
          </Card>

          {/* Extracted slots & Confirmation */}
          <div className="space-y-5 lg:col-span-5">
            <Card>
              <div className="flex items-center justify-between">
                <h2 className="text-base font-bold text-charcoal dark:text-white">Extracted Crop Details</h2>
                <StatusBadge status={readyToConfirm ? 'CONFIRMED' : 'COLLECTING'} />
              </div>
              <dl className="mt-4 space-y-2.5 text-sm">
                <div className="flex justify-between"><dt className="text-slate-500">Crop</dt><dd className="font-bold">{extracted.crop_name || '—'}</dd></div>
                <div className="flex justify-between"><dt className="text-slate-500">Variety</dt><dd className="font-bold">{extracted.variety_name || '—'}</dd></div>
                <div className="flex justify-between"><dt className="text-slate-500">Quantity (kg)</dt><dd className="font-bold tabular-nums">{extracted.quantity_kg ? `${Number(extracted.quantity_kg).toLocaleString('en-IN')} kg` : '—'}</dd></div>
                <div className="flex justify-between"><dt className="text-slate-500">Pickup Location</dt><dd className="font-bold">{extracted.village ? `${extracted.village}, ${extracted.district || 'Guntur'}` : '—'}</dd></div>
                <div className="flex justify-between"><dt className="text-slate-500">Expected Price/kg</dt><dd className="font-bold tabular-nums">{extracted.expected_price_per_kg ? formatINR(extracted.expected_price_per_kg) : '—'}</dd></div>
              </dl>
              <p className="mt-4 rounded-xl bg-amber-50 p-2.5 text-[11px] text-amber-900 dark:bg-amber-950/40 dark:text-amber-200">
                Safety gate: Listings are created only after explicit farmer confirmation of numeric quantities and location.
              </p>
              <Button className="mt-4 w-full" disabled={!readyToConfirm} onClick={confirmAndMatch}>
                <CheckCircle2 className="h-4 w-4" /> Confirm & Match Verified Buyers
              </Button>
            </Card>

            {createdAuction && (
              <Card className="border-forest/60">
                <p className="text-xs font-bold uppercase text-forest dark:text-emerald-400">
                  {createdAuction.preview ? 'Preview Match (Sign in to save)' : `Auction Created: ${createdAuction.auction_code}`}
                </p>
                <div className="mt-3 space-y-2">
                  {(createdAuction.matched_buyers || []).map((b: any, i: number) => (
                    <div key={i} className="flex items-center justify-between rounded-xl bg-forest-soft/70 px-3 py-2 text-xs dark:bg-emerald-950/60">
                      <span className="font-bold text-charcoal dark:text-white">{b.name}</span>
                      <span className="font-semibold text-forest dark:text-emerald-300">Match {b.score}%</span>
                    </div>
                  ))}
                </div>
              </Card>
            )}
          </div>
        </div>
      </main>
    </div>
  );
};
