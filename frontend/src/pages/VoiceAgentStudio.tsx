import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Link, useParams, useSearchParams } from 'react-router-dom';
import {
  AlertCircle,
  ExternalLink,
  Gavel,
  Mic,
  MicOff,
  PhoneOff,
  Radio,
  RotateCcw,
  Send,
  Volume2,
  VolumeX,
  Wrench,
} from 'lucide-react';
import { PublicNavbar } from '../components/PublicNavbar';
import { AgentStage, AudioWaveformBars, STAGE_LABELS, VoiceOrb } from '../components/VoiceOrb';
import { Button, StatusBadge } from '../components/UI';
import { useApp } from '../contexts/AppContext';
import { apiFetch, formatINR, formatKg } from '../services/api';

interface TranscriptItem {
  speaker: 'ai' | 'user';
  text: string;
  tools?: string[];
  sttEngine?: string;
}

interface ToolCallItem {
  name: string;
  args: Record<string, any>;
  result: Record<string, any>;
}

export const VoiceAgentStudio: React.FC = () => {
  const { auctionId, buyerId } = useParams();
  const [searchParams] = useSearchParams();
  const roleParam = searchParams.get('role');
  const isFpoMode = roleParam === 'fpo';
  const isBuyerMode = Boolean((auctionId && buyerId) || roleParam === 'buyer');
  const { user, pushToast, lastWsEvent, wsConnected, wsReconnectCount, savedFarmerSessionId, setSavedFarmerSessionId } = useApp();

  const [language, setLanguage] = useState<'te' | 'en'>('te');
  const [mode, setMode] = useState<'demo' | 'live'>('live');
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [sessionCode, setSessionCode] = useState<string>('');
  const [hasResumable, setHasResumable] = useState<any>(null);
  const [stage, setStage] = useState<AgentStage>('idle');
  const [audioLevel, setAudioLevel] = useState(0);
  const [muted, setMuted] = useState(false);
  const [ttsMuted, setTtsMuted] = useState(false);
  const [recording, setRecording] = useState(false);
  const [engines, setEngines] = useState<{ stt: string; llm: string; tts: string }>({ stt: '—', llm: '—', tts: '—' });
  const [transcript, setTranscript] = useState<TranscriptItem[]>([]);
  const [toolLog, setToolLog] = useState<ToolCallItem[]>([]);
  const [extracted, setExtracted] = useState<Record<string, any>>({});
  const [recommendations, setRecommendations] = useState<any>(null);
  const [fpoInventory, setFpoInventory] = useState<any[]>([]);
  const [auctionData, setAuctionData] = useState<any>(null);
  const [unreadCount, setUnreadCount] = useState(0);
  const [errorMsg, setErrorMsg] = useState('');
  const [fallbackInput, setFallbackInput] = useState(searchParams.get('prompt') || '');
  const pendingAnnouncementsRef = useRef<string[]>([]);

  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const micStreamRef = useRef<MediaStream | null>(null);
  const audioCtxRef = useRef<AudioContext | null>(null);
  const rafRef = useRef<number | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const ttsAudioRef = useRef<HTMLAudioElement | null>(null);
  const ttsAnalyserConnectedRef = useRef(false);
  const endRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [transcript.length]);

  const stopMeter = () => {
    if (rafRef.current) {
      cancelAnimationFrame(rafRef.current);
      rafRef.current = null;
    }
    setAudioLevel(0);
  };

  const cleanupMedia = useCallback(() => {
    stopMeter();
    if (mediaRecorderRef.current && mediaRecorderRef.current.state !== 'inactive') {
      mediaRecorderRef.current.stop();
    }
    micStreamRef.current?.getTracks().forEach((t) => t.stop());
    micStreamRef.current = null;
    if (ttsAudioRef.current) {
      ttsAudioRef.current.pause();
      ttsAudioRef.current.src = '';
    }
    window.speechSynthesis?.cancel?.();
  }, []);

  useEffect(() => () => cleanupMedia(), [cleanupMedia]);

  // Auto-restore persisted farmer OR FPO conversation, crop memory, active auction & offline bids on mount!
  useEffect(() => {
    if (isBuyerMode) return;
    if (isFpoMode) {
      const fpoId = user?.coordinator?.id;
      if (fpoId) {
        apiFetch(`/api/fpo/inventory?fpo_id=${encodeURIComponent(fpoId)}`)
          .then((inv) => setFpoInventory(inv.by_crop_variety || []))
          .catch(() => {});
        apiFetch(`/api/voice/fpo/active-session?fpo_id=${encodeURIComponent(fpoId)}`)
          .then((res) => {
            if (!res.found) return;
            setHasResumable(res);
            setSessionId(res.session_id);
            setSessionCode(res.session_code);
            setLanguage(res.language === 'en' ? 'en' : 'te');
            setTranscript(res.transcript || []);
            setExtracted(res.extracted || {});
            if (res.auction) setAuctionData(res.auction);
            if (res.recommendations) setRecommendations(res.recommendations);
            setEngines({
              stt: res.integrations?.stt?.engine || '—',
              llm: res.integrations?.gemini?.model || '—',
              tts: res.integrations?.tts?.engine || '—',
            });
          })
          .catch(() => {});
      }
      return;
    }
    const params = new URLSearchParams();
    if (user?.farmer?.id) params.set('farmer_id', user.farmer.id);
    else if (savedFarmerSessionId) params.set('session_id', savedFarmerSessionId);
    else return;
    apiFetch(`/api/voice/farmer/active-session?${params.toString()}`)
      .then((res) => {
        if (!res.found) return;
        setHasResumable(res);
        setSessionId(res.session_id);
        setSessionCode(res.session_code);
        setSavedFarmerSessionId(res.session_id);
        setLanguage(res.language === 'en' ? 'en' : 'te');
        setTranscript(res.transcript || []);
        setExtracted(res.extracted || {});
        if (res.auction) setAuctionData(res.auction);
        setUnreadCount((res.unread_events || []).length);
        setEngines({
          stt: res.integrations?.stt?.engine || '—',
          llm: res.integrations?.gemini?.model || '—',
          tts: res.integrations?.tts?.engine || '—',
        });
        if (res.unread_events?.length) {
          pushToast(`Restored session ${res.session_code} with ${res.unread_events.length} new bid update(s)!`, 'info');
        }
      })
      .catch(() => {});
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isBuyerMode, isFpoMode, user?.farmer?.id, user?.coordinator?.id]);

  // Refresh authoritative session/auction state on WebSocket events AND reconnects!
  useEffect(() => {
    if (!sessionId) return;
    apiFetch(`/api/voice/session/${sessionId}`)
      .then((res) => {
        if (res.auction) setAuctionData(res.auction);
        if (res.extracted) setExtracted(res.extracted);
        setUnreadCount((res.unread_events || []).length);
      })
      .catch(() => {});
  }, [lastWsEvent?.ts, wsReconnectCount, sessionId]);

  // Event-driven live AI bid announcement (queued safely if farmer is currently speaking!)
  useEffect(() => {
    if (isBuyerMode || !sessionId || !lastWsEvent) return;
    if (lastWsEvent.event !== 'bid_submitted' && lastWsEvent.event !== 'bid_updated') return;
    const evAuctionId = lastWsEvent.data?.auction_id;
    const myAuctionId = auctionData?.id || extracted?.auction_id;
    if (!myAuctionId || (evAuctionId && evAuctionId !== myAuctionId)) return;

    const price = lastWsEvent.data?.offered_price_per_kg;
    const net = Number(lastWsEvent.data?.net_amount || 0).toLocaleString('en-IN');
    const announcement =
      language === 'te'
        ? `మీ పంటకు కొత్త ధర వచ్చింది! ఒక కొనుగోలుదారు కిలోకి ₹${price || ''} (నికరంగా ₹${net}) అందించారు.`
        : `New offer received for your auction! A buyer offered ₹${price || ''}/kg (₹${net} net earnings).`;

    setTranscript((prev) => [...prev, { speaker: 'ai', text: announcement, tools: ['event:bid.received'] }]);
    if (recording) {
      pendingAnnouncementsRef.current.push(announcement);
      return;
    }
    apiFetch('/api/voice/tts', {
      method: 'POST',
      body: JSON.stringify({ text: announcement, language_code: language === 'te' ? 'te-IN' : 'en-IN' }),
    })
      .then((tts) => playTtsResponse(tts, announcement, 'collecting_bids'))
      .catch(() => {});
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [lastWsEvent?.ts]);

  const startAnalyserOnStream = (stream: MediaStream) => {
    const AudioCtx = window.AudioContext || (window as any).webkitAudioContext;
    if (!AudioCtx) return;
    const ctx = audioCtxRef.current || new AudioCtx();
    audioCtxRef.current = ctx;
    if (ctx.state === 'suspended') ctx.resume().catch(() => {});
    const analyser = ctx.createAnalyser();
    analyser.fftSize = 256;
    const src = ctx.createMediaStreamSource(stream);
    src.connect(analyser);
    const buf = new Uint8Array(analyser.frequencyBinCount);
    const tick = () => {
      analyser.getByteTimeDomainData(buf);
      let sum = 0;
      for (let i = 0; i < buf.length; i++) {
        const v = (buf[i] - 128) / 128;
        sum += v * v;
      }
      const rms = Math.sqrt(sum / buf.length);
      setAudioLevel(Math.min(1, rms * 3.8));
      rafRef.current = requestAnimationFrame(tick);
    };
    tick();
  };

  const playTtsResponse = useCallback(
    async (tts: any, fallbackText: string, afterStage: AgentStage) => {
      if (ttsMuted) {
        setStage(afterStage);
        return;
      }
      if (tts?.audio_base64 && ttsAudioRef.current) {
        try {
          setEngines((prev) => ({ ...prev, tts: tts.engine || 'tts' }));
          const audioEl = ttsAudioRef.current;
          audioEl.src = `data:${tts.mime_type || 'audio/wav'};base64,${tts.audio_base64}`;
          setStage('speaking');

          const AudioCtx = window.AudioContext || (window as any).webkitAudioContext;
          if (AudioCtx && !ttsAnalyserConnectedRef.current) {
            const ctx = audioCtxRef.current || new AudioCtx();
            audioCtxRef.current = ctx;
            const analyser = ctx.createAnalyser();
            analyser.fftSize = 256;
            const mediaSrc = ctx.createMediaElementSource(audioEl);
            mediaSrc.connect(analyser);
            analyser.connect(ctx.destination);
            ttsAnalyserConnectedRef.current = true;
            const buf = new Uint8Array(analyser.frequencyBinCount);
            const loop = () => {
              if (!audioEl.paused && !audioEl.ended) {
                analyser.getByteTimeDomainData(buf);
                let sum = 0;
                for (let i = 0; i < buf.length; i++) {
                  const v = (buf[i] - 128) / 128;
                  sum += v * v;
                }
                setAudioLevel(Math.min(1, Math.sqrt(sum / buf.length) * 3.5));
                rafRef.current = requestAnimationFrame(loop);
              }
            };
            audioEl.onplay = () => {
              if (ctx.state === 'suspended') ctx.resume().catch(() => {});
              loop();
            };
          } else {
            audioEl.onplay = () => setAudioLevel(0.35);
          }
          audioEl.onended = () => {
            stopMeter();
            setStage(afterStage);
          };
          audioEl.onerror = () => {
            stopMeter();
            setStage(afterStage);
          };
          await audioEl.play();
          return;
        } catch {
          stopMeter();
        }
      }
      // Honest browser SpeechSynthesis fallback only if backend TTS unavailable
      if ('speechSynthesis' in window && fallbackText) {
        setStage('speaking');
        setAudioLevel(0.3);
        const u = new SpeechSynthesisUtterance(fallbackText);
        u.lang = language === 'te' ? 'te-IN' : 'en-IN';
        u.onend = () => {
          stopMeter();
          setStage(afterStage);
        };
        u.onerror = () => {
          stopMeter();
          setStage(afterStage);
        };
        window.speechSynthesis.speak(u);
      } else {
        setStage(afterStage);
      }
    },
    [language, ttsMuted]
  );

  const startConversation = async (forceNew = false) => {
    setErrorMsg('');
    if (forceNew) {
      setToolLog([]);
      setTranscript([]);
      setExtracted({});
      setAuctionData(null);
      setUnreadCount(0);
    }
    setStage('connecting');
    try {
      const res = await apiFetch('/api/voice/session', {
        method: 'POST',
        body: JSON.stringify({
          agent_role: isFpoMode ? 'fpo' : isBuyerMode ? 'buyer' : 'farmer',
          language,
          mode,
          farmer_id: (!isFpoMode && user?.farmer?.id) || null,
          fpo_id: (isFpoMode && user?.coordinator?.id) || null,
          auction_id: auctionId || null,
          buyer_id: buyerId || user?.buyer?.id || null,
          speak_greeting: true,
          resume_if_active: !forceNew,
          force_new: forceNew,
        }),
      });
      setSessionId(res.session_id);
      setSessionCode(res.session_code);
      if (!isBuyerMode && !isFpoMode) setSavedFarmerSessionId(res.session_id);
      setHasResumable(res);
      setExtracted(res.extracted || {});
      if (res.auction) setAuctionData(res.auction);
      if (res.recommendations) setRecommendations(res.recommendations);
      setEngines({
        stt: res.integrations?.stt?.engine || 'missing',
        llm: res.integrations?.gemini?.model || 'missing',
        tts: res.tts?.engine || res.integrations?.tts?.engine || 'missing',
      });
      if (res.resumed && (res.transcript || []).length > 0) {
        setTranscript([...res.transcript, { speaker: 'ai', text: res.greeting }]);
        if (res.unread_events?.length) {
          apiFetch(`/api/voice/session/${res.session_id}/ack-events`, { method: 'POST' }).catch(() => {});
          setUnreadCount(0);
        }
      } else {
        setTranscript([{ speaker: 'ai', text: res.greeting }]);
      }
      await playTtsResponse(res.tts, res.greeting, res.auction ? 'collecting_bids' : 'idle');
    } catch (e: any) {
      setStage('connection_failed');
      setErrorMsg(e.message || 'Could not start AI voice session. Ensure backend is running on port 8000.');
    }
  };

  const pauseAndCloseUi = async () => {
    cleanupMedia();
    setRecording(false);
    if (sessionId) {
      await apiFetch(`/api/voice/session/${sessionId}/close`, { method: 'POST' }).catch(() => {});
      pushToast('Voice session paused — conversation, auction & bids are saved.', 'info');
    }
    setStage('idle');
  };

  const sendRecordedAudio = async (blob: Blob) => {
    if (!sessionId) return;
    setStage('processing');
    setErrorMsg('');
    const fd = new FormData();
    fd.append('session_id', sessionId);
    fd.append('with_tts', String(!ttsMuted));
    fd.append('file', blob, 'speech.webm');
    try {
      const res = await apiFetch('/api/voice/audio-turn', { method: 'POST', body: fd });
      if (res.mode === 'error' || res.mode === 'missing_credentials') {
        setErrorMsg(res.error || 'Could not process audio.');
        setStage('idle');
        return;
      }
      if (res.stt_engine) setEngines((prev) => ({ ...prev, stt: res.stt_engine }));
      setTranscript((prev) => [
        ...prev,
        { speaker: 'user', text: res.transcript, sttEngine: res.stt_engine },
        { speaker: 'ai', text: res.reply, tools: (res.tool_calls || []).map((t: any) => t.name) },
      ]);
      if (res.tool_calls?.length) setToolLog((prev) => [...res.tool_calls, ...prev].slice(0, 12));
      setExtracted(res.extracted || {});
      const nextStage: AgentStage = (res.stage as AgentStage) || 'idle';
      await playTtsResponse(res.tts, res.reply, nextStage);
      // Pull fresh auction state if created/updated
      const snap = await apiFetch(`/api/voice/session/${sessionId}`).catch(() => null);
      if (snap?.auction) setAuctionData(snap.auction);
      if (snap?.recommendations) setRecommendations(snap.recommendations);
      if (snap?.extracted) setExtracted(snap.extracted);
    } catch (e: any) {
      setErrorMsg(e.message || 'Voice turn failed.');
      setStage('connection_failed');
    }
  };

  const toggleRecording = async () => {
    if (!sessionId) {
      await startConversation(false);
      return;
    }
    if (recording) {
      mediaRecorderRef.current?.stop();
      stopMeter();
      micStreamRef.current?.getTracks().forEach((t) => t.stop());
      setRecording(false);
      return;
    }
    // Interrupt any currently playing AI speech (barge-in!)
    if (ttsAudioRef.current) {
      ttsAudioRef.current.pause();
      ttsAudioRef.current.currentTime = 0;
    }
    window.speechSynthesis?.cancel?.();
    setErrorMsg('');
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      micStreamRef.current = stream;
      if (muted) {
        stream.getAudioTracks().forEach((t) => (t.enabled = false));
      }
      const mimeType = MediaRecorder.isTypeSupported('audio/webm;codecs=opus')
        ? 'audio/webm;codecs=opus'
        : MediaRecorder.isTypeSupported('audio/webm')
        ? 'audio/webm'
        : '';
      const recorder = mimeType ? new MediaRecorder(stream, { mimeType }) : new MediaRecorder(stream);
      chunksRef.current = [];
      recorder.ondataavailable = (evt) => {
        if (evt.data.size > 0) chunksRef.current.push(evt.data);
      };
      recorder.onstop = () => {
        const blob = new Blob(chunksRef.current, { type: mimeType || 'audio/webm' });
        if (blob.size > 1200) sendRecordedAudio(blob);
        else {
          setErrorMsg('Clip was too short. Tap the orb, speak clearly for 2+ seconds, then tap Stop.');
          setStage('idle');
        }
      };
      mediaRecorderRef.current = recorder;
      recorder.start(150);
      setRecording(true);
      setStage('listening');
      startAnalyserOnStream(stream);
    } catch {
      setStage('connection_failed');
      setErrorMsg('Microphone permission denied or no microphone detected. Allow mic access in your browser address bar and retry.');
    }
  };

  const sendTextFallback = async (e: React.FormEvent) => {
    e.preventDefault();
    const msg = fallbackInput.trim();
    if (!msg || !sessionId || stage === 'processing') return;
    setFallbackInput('');
    setStage('processing');
    setTranscript((prev) => [...prev, { speaker: 'user', text: msg }]);
    try {
      const res = await apiFetch('/api/voice/converse', {
        method: 'POST',
        body: JSON.stringify({ session_id: sessionId, message: msg, with_tts: !ttsMuted }),
      });
      if (res.mode === 'error' || res.mode === 'missing_credentials') {
        setErrorMsg(res.error || 'AI service error.');
        setStage('connection_failed');
        return;
      }
      setTranscript((prev) => [...prev, { speaker: 'ai', text: res.reply, tools: (res.tool_calls || []).map((t: any) => t.name) }]);
      if (res.tool_calls?.length) setToolLog((prev) => [...res.tool_calls, ...prev].slice(0, 12));
      setExtracted(res.extracted || {});
      await playTtsResponse(res.tts, res.reply, (res.stage as AgentStage) || 'idle');
      const snap = await apiFetch(`/api/voice/session/${sessionId}`).catch(() => null);
      if (snap?.auction) setAuctionData(snap.auction);
      if (snap?.recommendations) setRecommendations(snap.recommendations);
      if (snap?.extracted) setExtracted(snap.extracted);
    } catch (err: any) {
      setErrorMsg(err.message || 'Turn failed.');
      setStage('connection_failed');
    }
  };

  const toggleMute = () => {
    const next = !muted;
    setMuted(next);
    micStreamRef.current?.getAudioTracks().forEach((t) => (t.enabled = !next));
    pushToast(next ? 'Microphone muted' : 'Microphone unmuted', 'info');
  };

  return (
    <div className="flex min-h-screen flex-col bg-[#f7f4ec] dark:bg-[#0b1411]">
      <PublicNavbar />
      <audio ref={ttsAudioRef} className="hidden" />

      <main className="mx-auto grid w-full max-w-7xl flex-1 gap-6 px-4 py-6 sm:px-6 lg:grid-cols-12 lg:px-8">
        {/* LEFT / CENTER: Full-screen Conversational Voice Orb */}
        <section className="flex flex-col justify-between rounded-3xl border border-[#dfd9c8] bg-white p-6 shadow-sm dark:border-emerald-900/60 dark:bg-[#111d18] lg:col-span-7">
          {/* Top bar */}
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <span className="inline-flex items-center gap-1.5 rounded-full bg-forest/10 px-3 py-1 text-[11px] font-bold uppercase tracking-wide text-forest dark:bg-emerald-950 dark:text-emerald-300">
                <Radio className={`h-3 w-3 ${sessionId ? 'animate-pulse' : ''}`} />
                {isFpoMode ? 'FPO AI Voice Broker (Collective Inventory)' : isBuyerMode ? 'Independent Buyer Voice Session' : 'Farmer AI Voice Broker'}
              </span>
              {sessionCode && <span className="ml-2 font-mono text-xs text-slate-500">{sessionCode}</span>}
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <select
                value={mode}
                onChange={(e) => setMode(e.target.value as 'demo' | 'live')}
                disabled={Boolean(sessionId)}
                className="rounded-xl border border-[#dfd9c8] bg-canvas px-2.5 py-1.5 text-xs font-bold dark:border-emerald-800 dark:bg-[#0b1411]"
              >
                <option value="live">Live Mode (Registered Users Only)</option>
                <option value="demo">Single-Laptop Voice Session</option>
              </select>
              <select
                value={language}
                onChange={(e) => setLanguage(e.target.value as 'te' | 'en')}
                disabled={Boolean(sessionId)}
                className="rounded-xl border border-[#dfd9c8] bg-canvas px-2.5 py-1.5 text-xs font-bold dark:border-emerald-800 dark:bg-[#0b1411]"
              >
                <option value="te">తెలుగు (te-IN)</option>
                <option value="en">English (en-IN)</option>
              </select>
            </div>
          </div>

          {/* Center Orb & Real Waveform */}
          <div className="my-8 flex flex-col items-center justify-center">
            <VoiceOrb stage={stage} audioLevel={audioLevel} size="lg" interactive onClick={toggleRecording} />
            <div className="mt-6 text-center">
              <p className="text-lg font-extrabold text-[#12261e] dark:text-white">
                {language === 'te' ? STAGE_LABELS[stage].te : STAGE_LABELS[stage].en}
              </p>
              <p className="mt-1 text-xs text-slate-500">
                {!sessionId
                  ? 'Click Start Conversation to activate the AI broker and hear the Telugu greeting.'
                  : recording
                  ? 'Speaking into mic — tap the orb again to finish and send.'
                  : stage === 'processing'
                  ? 'Transcribing speech → running Gemini tools → generating audio reply...'
                  : 'Tap the orb to speak naturally in Telugu or English.'}
              </p>
            </div>
            <div className="mt-4 w-full max-w-sm">
              <AudioWaveformBars level={audioLevel} active={recording || stage === 'speaking'} />
            </div>

            {errorMsg && (
              <div className="mt-4 flex max-w-md items-start gap-2 rounded-2xl border border-red-200 bg-red-50 p-3 text-xs text-red-800 dark:border-red-900 dark:bg-red-950/50 dark:text-red-200">
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
                <div className="flex-1">
                  <p className="font-semibold">{errorMsg}</p>
                  <button onClick={() => setErrorMsg('')} className="mt-1 underline">Dismiss</button>
                </div>
              </div>
            )}
          </div>

            {/* Primary Voice Controls */}
          <div className="space-y-4">
            <div className="flex flex-wrap items-center justify-center gap-2.5">
              {!sessionId ? (
                <>
                  <Button size="lg" onClick={() => startConversation(false)} className="px-7">
                    <Mic className="h-5 w-5" /> {hasResumable ? 'Resume Conversation' : 'Start Conversation'}
                  </Button>
                  {!isBuyerMode && hasResumable && (
                    <Button variant="outline" onClick={() => startConversation(true)}>
                      Start New
                    </Button>
                  )}
                </>
              ) : (
                <>
                  <Button
                    size="lg"
                    variant={recording ? 'amber' : 'primary'}
                    onClick={toggleRecording}
                    disabled={stage === 'processing'}
                  >
                    {recording ? <MicOff className="h-5 w-5" /> : <Mic className="h-5 w-5" />}
                    {recording ? 'Stop & Send Audio' : 'Tap to Speak'}
                  </Button>
                  <Button variant="outline" onClick={toggleMute} aria-label="Mute or unmute mic">
                    {muted ? <MicOff className="h-4 w-4 text-red-600" /> : <Mic className="h-4 w-4" />}
                    {muted ? 'Unmute' : 'Mute'}
                  </Button>
                  <Button variant="ghost" onClick={() => setTtsMuted((m) => !m)} aria-label="Toggle AI voice audio">
                    {ttsMuted ? <VolumeX className="h-4 w-4" /> : <Volume2 className="h-4 w-4" />}
                  </Button>
                  <Button variant="outline" onClick={pauseAndCloseUi} title="Stops mic while preserving conversation & auction">
                    <PhoneOff className="h-4 w-4" /> Pause / Close
                  </Button>
                  {!isBuyerMode && (
                    <Button variant="ghost" size="sm" onClick={() => startConversation(true)}>
                      New Session
                    </Button>
                  )}
                </>
              )}
              {stage === 'connection_failed' && (
                <Button variant="outline" onClick={() => startConversation(false)}><RotateCcw className="h-4 w-4" /> Retry</Button>
              )}
            </div>

            {/* Honest engine & WS sync metadata bar */}
            <div className="flex flex-wrap justify-center gap-3 border-t border-[#ece7d8] pt-3 text-[10px] font-semibold uppercase tracking-wide text-slate-500 dark:border-emerald-950">
              <span className={wsConnected ? 'text-forest dark:text-emerald-400' : 'text-amberwarm'}>
                ● {wsConnected ? 'Live Sync' : 'Reconnecting'}
              </span>
              {unreadCount > 0 && <span className="text-amberwarm">• {unreadCount} Unread Bid(s)</span>}
              <span>•</span>
              <span>STT: {engines.stt}</span>
              <span>•</span>
              <span>LLM: {engines.llm}</span>
              <span>•</span>
              <span>TTS: {engines.tts}</span>
              <span>•</span>
              <span>Mode: {mode}</span>
            </div>

            {/* Optional accessible fallback input (voice is primary) */}
            {sessionId && (
              <form onSubmit={sendTextFallback} className="flex items-center gap-2">
                <input
                  value={fallbackInput}
                  onChange={(e) => setFallbackInput(e.target.value)}
                  placeholder={language === 'te' ? 'ఐచ్ఛికం: మైక్ లేకపోతే ఇక్కడ టైప్ చేయండి...' : 'Optional fallback: type if no mic available...'}
                  className="flex-1 rounded-xl border border-[#dfd9c8] bg-canvas px-3.5 py-2 text-xs dark:border-emerald-900 dark:bg-[#0b1411]"
                />
                <Button type="submit" size="sm" variant="secondary" disabled={!fallbackInput.trim() || stage === 'processing'}>
                  <Send className="h-3.5 w-3.5" />
                </Button>
              </form>
            )}
          </div>
        </section>

        {/* RIGHT: Live Memory, Tool Execution Log, Matched Buyers & Transcript */}
        <aside className="flex flex-col gap-4 lg:col-span-5">
          {/* FPO Collective Inventory Card (live DB-derived) */}
          {isFpoMode && (
            <div className="rounded-3xl border border-emerald-200 bg-white p-5 dark:border-emerald-900/60 dark:bg-[#111d18]">
              <div className="flex items-center justify-between gap-2">
                <h2 className="text-xs font-extrabold uppercase tracking-wide text-forest dark:text-emerald-400">
                  Collective FPO Inventory
                </h2>
                <Link to="/coordinator" className="text-[11px] font-bold text-forest hover:underline">
                  Manage FPO →
                </Link>
              </div>
              {fpoInventory.length === 0 ? (
                <p className="mt-2 text-xs text-slate-500">
                  No authorised farmer contributions yet. Ask your member farmers to contribute crops under your FPO.
                </p>
              ) : (
                <div className="mt-3 space-y-2 text-xs">
                  {fpoInventory.map((g: any, i: number) => (
                    <div key={i} className="rounded-xl border border-sage-light/70 bg-canvas p-3 dark:border-emerald-900 dark:bg-[#0b1411]">
                      <div className="flex items-center justify-between">
                        <span className="font-extrabold">{g.crop_name} — {g.variety_name || 'Standard'}</span>
                        <span className="font-extrabold text-forest tabular-nums">{formatKg(g.total_authorised_kg || 0)}</span>
                      </div>
                      <p className="mt-1 text-[11px] text-slate-500">
                        Available: <strong>{formatKg(g.available_kg || 0)}</strong> • Reserved: <strong>{formatKg(g.reserved_kg || 0)}</strong> • Sold: <strong>{formatKg(g.sold_kg || 0)}</strong> • {g.contributing_farmers_count || 0} farmer(s)
                      </p>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          {/* Extracted Crop Details & Deal Link */}
          <div className="rounded-3xl border border-[#dfd9c8] bg-white p-5 dark:border-emerald-900/60 dark:bg-[#111d18]">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-extrabold uppercase tracking-wide text-forest dark:text-emerald-400">
                Live Session Memory
              </h2>
              <StatusBadge status={stage.toUpperCase()} />
            </div>
            <dl className="mt-3 grid grid-cols-2 gap-x-4 gap-y-2 text-xs">
              <div><dt className="text-slate-500">Crop</dt><dd className="font-bold">{extracted.crop_name || '—'}</dd></div>
              <div><dt className="text-slate-500">Variety</dt><dd className="font-bold">{extracted.variety_name || '—'}</dd></div>
              <div><dt className="text-slate-500">Normalized Qty</dt><dd className="font-bold tabular-nums">{extracted.quantity_kg ? formatKg(extracted.quantity_kg) : '—'}</dd></div>
              <div><dt className="text-slate-500">Location</dt><dd className="font-bold">{extracted.village ? `${extracted.village}, ${extracted.district || 'Guntur'}` : '—'}</dd></div>
              <div><dt className="text-slate-500">Expected Price/kg</dt><dd className="font-bold tabular-nums">{extracted.expected_price_per_kg ? formatINR(extracted.expected_price_per_kg) : '—'}</dd></div>
              <div><dt className="text-slate-500">Quality (Declared)</dt><dd className="font-bold">{extracted.quality_description || '—'}</dd></div>
            </dl>
            {extracted.deal_id && (
              <Link to={`/conference/${extracted.deal_id}`} className="mt-4 block">
                <Button size="sm" variant="amber" className="w-full">
                  Join 3-Way Conference Audio Room ({extracted.deal_token_code}) →
                </Button>
              </Link>
            )}
          </div>

          {/* Live Dynamic Registered Buyer Recommendations / Honest No-Match Card */}
          {!isBuyerMode && recommendations && (
            <div className="rounded-3xl border border-[#dfd9c8] bg-white p-5 dark:border-emerald-900/60 dark:bg-[#111d18]">
              <div className="flex items-center justify-between gap-2">
                <h2 className="text-xs font-extrabold uppercase tracking-wide text-forest dark:text-emerald-400">
                  Registered Buyer Matches
                </h2>
                <span className="rounded-full bg-forest/10 px-2 py-0.5 text-[10px] font-bold text-forest">
                  {recommendations.recommended_buyers?.length || 0} / {recommendations.diagnostics?.total_registered_buyers ?? 0}
                </span>
              </div>
              {recommendations.recommended_buyers?.length > 0 ? (
                <div className="mt-3 space-y-2">
                  {recommendations.recommended_buyers.map((b: any) => (
                    <div key={b.buyer_id} className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-sage-light/70 bg-canvas p-3 text-xs dark:border-emerald-900 dark:bg-[#0b1411]">
                      <div className="min-w-0">
                        <p className="font-extrabold truncate">{b.business_name}</p>
                        <p className="text-[11px] text-slate-500">
                          {b.required_crop} • Cap {formatKg(b.purchase_capacity_kg)} {b.max_price_per_kg ? `• ≤ ₹${b.max_price_per_kg}/kg` : ''}
                        </p>
                      </div>
                      {b.proposal_status ? (
                        <StatusBadge status={b.proposal_status} />
                      ) : (
                        <Button
                          size="sm"
                          onClick={async () => {
                            try {
                              await apiFetch('/api/proposals', {
                                method: 'POST',
                                body: JSON.stringify({ lot_id: recommendations.lot_id, buyer_ids: [b.buyer_id] }),
                              });
                              pushToast(`Proposal sent to ${b.business_name}!`, 'success');
                              const snap = sessionId ? await apiFetch(`/api/voice/session/${sessionId}`).catch(() => null) : null;
                              if (snap?.recommendations) setRecommendations(snap.recommendations);
                              if (snap?.auction) setAuctionData(snap.auction);
                            } catch (err: any) {
                              pushToast(err.message || 'Could not send proposal', 'error');
                            }
                          }}
                        >
                          Send Proposal
                        </Button>
                      )}
                    </div>
                  ))}
                </div>
              ) : (
                <div className="mt-2.5 rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs text-amber-950 dark:border-amber-900 dark:bg-amber-950/30 dark:text-amber-200">
                  <p className="font-bold">
                    No registered buyer currently buys {recommendations.lot_summary?.crop_name} ({formatKg(recommendations.lot_summary?.quantity_kg || 0)}).
                  </p>
                  <p className="mt-1 text-[11px]">
                    Reason: <strong>{String(recommendations.diagnostics?.no_match_reason || 'crop_mismatch').replace(/_/g, ' ')}</strong>.
                    Checked <strong>{recommendations.diagnostics?.total_registered_buyers ?? 0}</strong> registered buyers.
                  </p>
                  <p className="mt-1 text-[11px]">
                    Register a Buyer with <strong>{recommendations.lot_summary?.crop_name}</strong> in Purchasing Requirements (or edit an existing buyer&apos;s Purchasing Profile in Buyer Dashboard), then refresh.
                  </p>
                  <div className="mt-2 flex flex-wrap gap-2">
                    <Link to="/register" className="font-bold text-forest underline">Register Buyer</Link>
                    <Link to="/farmer" className="font-bold text-forest underline">Open Recommendations &amp; Diagnostics</Link>
                  </div>
                </div>
              )}
            </div>
          )}

          {/* Real Live Auction & Buyer Voice Tabs */}
          {auctionData && (
            <div className="rounded-3xl border border-forest/40 bg-forest-soft/50 p-5 dark:border-emerald-700 dark:bg-emerald-950/40">
              <div className="flex items-center justify-between">
                <span className="inline-flex items-center gap-1.5 text-xs font-extrabold uppercase text-forest dark:text-emerald-300">
                  <Gavel className="h-3.5 w-3.5" /> {auctionData.auction_code}
                </span>
                <StatusBadge status={auctionData.status} />
              </div>
              <p className="mt-1 text-[11px] text-slate-600 dark:text-slate-300">
                Open independent buyer voice tabs below to submit real bids:
              </p>
              <div className="mt-2.5 space-y-1.5">
                {(auctionData.matched_buyers || []).map((b: any) => (
                  <div key={b.buyer_id} className="flex items-center justify-between rounded-xl bg-white px-3 py-2 text-xs dark:bg-[#111d18]">
                    <span className="font-bold truncate">{b.name}</span>
                    <Link
                      to={`/voice/buyer/${auctionData.id}/${b.buyer_id}`}
                      target="_blank"
                      className="inline-flex shrink-0 items-center gap-1 font-bold text-forest hover:underline dark:text-emerald-300"
                    >
                      Buyer Voice <ExternalLink className="h-3 w-3" />
                    </Link>
                  </div>
                ))}
              </div>
              {(auctionData.rankings || []).length > 0 && (
                <div className="mt-3 space-y-1 border-t border-sage-light pt-2.5 text-xs">
                  <p className="font-bold text-forest">Live Net-Ranked Bids ({auctionData.rankings.length}):</p>
                  {auctionData.rankings.map((r: any) => (
                    <div key={r.bid_id} className="flex justify-between">
                      <span>#{r.rank} {r.buyer_name}</span>
                      <span className="font-extrabold tabular-nums">{formatINR(r.net_amount)}</span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          {/* Live Transcript */}
          <div className="flex flex-1 flex-col rounded-3xl border border-[#dfd9c8] bg-white p-5 dark:border-emerald-900/60 dark:bg-[#111d18]">
            <h2 className="text-sm font-extrabold uppercase tracking-wide text-charcoal dark:text-white">
              Conversation Transcript
            </h2>
            <div className="mt-3 h-52 flex-1 space-y-2.5 overflow-y-auto pr-1">
              {transcript.length === 0 ? (
                <p className="py-12 text-center text-xs text-slate-500">Transcript appears live as you speak.</p>
              ) : (
                transcript.map((m, idx) => (
                  <div key={idx} className={`flex ${m.speaker === 'user' ? 'justify-end' : 'justify-start'}`}>
                    <div
                      className={`max-w-[90%] rounded-2xl px-3.5 py-2 text-xs leading-relaxed telugu-text ${
                        m.speaker === 'user'
                          ? 'bg-forest text-white'
                          : 'border border-[#dfd9c8] bg-canvas text-charcoal dark:border-emerald-900 dark:bg-[#0b1411] dark:text-slate-100'
                      }`}
                    >
                      {m.text}
                      {m.tools && m.tools.length > 0 && (
                        <div className="mt-1 flex flex-wrap gap-1">
                          {m.tools.map((tn, i) => (
                            <span key={i} className="rounded bg-forest/15 px-1.5 py-0.5 font-mono text-[9px] text-forest dark:text-emerald-300">
                              ⚙ {tn}
                            </span>
                          ))}
                        </div>
                      )}
                    </div>
                  </div>
                ))
              )}
              <div ref={endRef} />
            </div>
          </div>

          {/* Tool Execution Audit Log */}
          {toolLog.length > 0 && (
            <div className="rounded-2xl border border-[#dfd9c8] bg-white/80 p-4 dark:border-emerald-900/60 dark:bg-[#111d18]">
              <p className="mb-2 flex items-center gap-1.5 text-[11px] font-bold uppercase text-amberwarm">
                <Wrench className="h-3.5 w-3.5" /> Real Backend Tool Calls Executed
              </p>
              <div className="max-h-24 space-y-1 overflow-y-auto font-mono text-[10px] text-slate-600 dark:text-slate-300">
                {toolLog.map((t, i) => (
                  <div key={i}>• {t.name}({JSON.stringify(t.args).slice(0, 60)})</div>
                ))}
              </div>
            </div>
          )}
        </aside>
      </main>
    </div>
  );
};
