import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Link, useParams, useSearchParams } from 'react-router-dom';
import {
  AlertCircle,
  ArrowLeft,
  ChevronDown,
  ChevronUp,
  ExternalLink,
  Gavel,
  Globe,
  MessageSquare,
  Mic,
  MicOff,
  Pause,
  RotateCcw,
  Send,
  Settings2,
  Volume2,
  VolumeX,
} from 'lucide-react';
import { RythuBotCharacter, RythuBotRoleVariant, RythuBotSpeechBubble, RythuBotVoiceState } from '../components/RythuBot';
import { AgentStage, AudioWaveformBars, STAGE_LABELS } from '../components/VoiceOrb';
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

const JOURNEY_STEPS = {
  farmer: {
    en: ['Crop', 'Confirm', 'Buyers', 'Bids', 'Deal'],
    te: ['పంట', 'నిర్ధారణ', 'కొనుగోలుదారులు', 'ధరలు', 'ఒప్పందం'],
  },
  buyer: {
    en: ['Needs', 'Proposals', 'Compare', 'Bid', 'Deal'],
    te: ['అవసరాలు', 'ప్రతిపాదనలు', 'పోలిక', 'బిడ్', 'ఒప్పందం'],
  },
  fpo: {
    en: ['Inventory', 'Pool', 'Buyers', 'Bids', 'Deal'],
    te: ['నిల్వలు', 'పూల్', 'కొనుగోలుదారులు', 'ధరలు', 'ఒప్పందం'],
  },
};

function sanitizeBrandText(text: string): string {
  return text
    .replace(/రైతుబిడ్ ఏఐ/g, 'రైతుసారథి ఏఐ')
    .replace(/రైతుబిడ్ AI/g, 'రైతుసారథి AI')
    .replace(/రైతుబిడ్/g, 'రైతుసారథి')
    .replace(/RythuBid AI/gi, 'RythuSaarathi AI')
    .replace(/RythuBid/gi, 'RythuSaarathi');
}

export const VoiceAgentStudio: React.FC = () => {
  const { auctionId, buyerId } = useParams();
  const [searchParams] = useSearchParams();
  const roleParam = searchParams.get('role');
  const isFpoMode = roleParam === 'fpo';
  const isBuyerMode = Boolean((auctionId && buyerId) || roleParam === 'buyer');
  const mascotVariant: RythuBotRoleVariant = isFpoMode ? 'fpo' : isBuyerMode ? 'buyer' : 'farmer';
  const backRoute = isFpoMode ? '/coordinator' : isBuyerMode ? '/buyer' : '/farmer';

  const { user, lang, setLang, pushToast, lastWsEvent, wsConnected, wsReconnectCount, savedFarmerSessionId, setSavedFarmerSessionId } = useApp();

  const language = lang;
  const setLanguage = setLang;
  const [mode] = useState<'demo' | 'live'>('live');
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
  const [showHistory, setShowHistory] = useState(false);
  const [showDiag, setShowDiag] = useState(false);

  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const micStreamRef = useRef<MediaStream | null>(null);
  const audioCtxRef = useRef<AudioContext | null>(null);
  const rafRef = useRef<number | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const ttsAudioRef = useRef<HTMLAudioElement | null>(null);
  const audioUnlockedRef = useRef(false);
  const waveTimerRef = useRef<number | null>(null);
  const endRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (showHistory) endRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [transcript.length, showHistory]);

  const stopMeter = () => {
    if (rafRef.current) {
      cancelAnimationFrame(rafRef.current);
      rafRef.current = null;
    }
    if (waveTimerRef.current) {
      window.clearInterval(waveTimerRef.current);
      waveTimerRef.current = null;
    }
    setAudioLevel(0);
  };

  // Unlock HTML5 <audio> playback on first user gesture (required on iOS Safari & installed PWAs).
  const unlockAudioPlayback = () => {
    if (audioUnlockedRef.current) return;
    const el = ttsAudioRef.current;
    if (!el) return;
    try {
      // Tiny valid 1-sample silent WAV to satisfy mobile browser autoplay unlock
      el.src = 'data:audio/wav;base64,UklGRigAAABXQVZFZm10IBIAAAABAAEARKwAAIhYAQACABAAAABkYXRhAgAAAAEA';
      el.volume = 1;
      el.muted = false;
      const p = el.play();
      if (p && typeof p.then === 'function') {
        p.then(() => {
          el.pause();
          el.currentTime = 0;
          audioUnlockedRef.current = true;
        }).catch(() => {});
      }
    } catch {
      // ignore unlock errors
    }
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

  // Auto-restore persisted Farmer or FPO session on mount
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
        setTranscript(res.transcript || []);
        setExtracted(res.extracted || {});
        if (res.auction) setAuctionData(res.auction);
        setUnreadCount((res.unread_events || []).length);
        setEngines({
          stt: res.integrations?.stt?.engine || '—',
          llm: res.integrations?.gemini?.model || '—',
          tts: res.integrations?.tts?.engine || '—',
        });
      })
      .catch(() => {});
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isBuyerMode, isFpoMode, user?.farmer?.id, user?.coordinator?.id]);

  // Refresh authoritative session/auction state on WS events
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
      setAudioLevel(Math.min(1, Math.sqrt(sum / buf.length) * 3.8));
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
      // Pause any active mic recorder so AI speaker output is never transcribed back as user speech.
      if (mediaRecorderRef.current && mediaRecorderRef.current.state === 'recording') {
        mediaRecorderRef.current.stop();
        micStreamRef.current?.getTracks().forEach((t) => t.stop());
        setRecording(false);
      }
      stopMeter();

      if (tts?.audio_base64 && ttsAudioRef.current) {
        try {
          setEngines((prev) => ({ ...prev, tts: tts.engine || 'server_tts' }));
          const audioEl = ttsAudioRef.current;
          audioEl.pause();
          audioEl.muted = false;
          audioEl.volume = 1;
          audioEl.src = `data:${tts.mime_type || 'audio/mpeg'};base64,${tts.audio_base64}`;
          audioEl.currentTime = 0;
          setStage('speaking');

          let step = 0;
          const startPulse = () => {
            if (waveTimerRef.current) window.clearInterval(waveTimerRef.current);
            waveTimerRef.current = window.setInterval(() => {
              step += 1;
              setAudioLevel(0.28 + Math.abs(Math.sin(step * 0.7)) * 0.48);
            }, 90);
          };

          audioEl.onplay = () => startPulse();
          audioEl.onended = () => {
            stopMeter();
            setStage(afterStage);
          };
          audioEl.onerror = () => {
            stopMeter();
            setErrorMsg(
              language === 'te'
                ? 'ఆడియో ప్లే చేయలేకపోయాము. మళ్ళీ మాట్లాడటానికి బటన్ నొక్కండి.'
                : 'Audio playback error. Please tap the button to retry.'
            );
            setStage(afterStage);
          };

          // Play directly through HTML5 <audio> (NOT trapped in a suspended AudioContext!).
          await audioEl.play();
          audioUnlockedRef.current = true;
          return;
        } catch (err: any) {
          stopMeter();
          const msg =
            language === 'te'
              ? 'బ్రౌజర్ ఆటోప్లే ఆడియోను ఆపింది. దయచేసి స్పీకర్ లేదా మైక్ బటన్ నొక్కండి.'
              : `Audio autoplay blocked (${err?.message || 'tap to allow audio'}). Tap the speaker or mic button to resume.`;
          setErrorMsg(msg);
          setStage(afterStage);
          return;
        }
      }

      // Honest browser Web Speech fallback (only when server TTS is unavailable)
      if ('speechSynthesis' in window && fallbackText) {
        const wantPrefix = language === 'te' ? 'te' : 'en';
        const voices = window.speechSynthesis.getVoices();
        const match =
          voices.find((v) => v.lang.toLowerCase() === (language === 'te' ? 'te-in' : 'en-in')) ||
          voices.find((v) => v.lang.toLowerCase().startsWith(wantPrefix));
        if (language === 'te' && !match) {
          setErrorMsg('Server Telugu TTS is temporarily unavailable and this device has no Telugu OS voice installed.');
          setStage(afterStage);
          return;
        }
        window.speechSynthesis.cancel();
        window.speechSynthesis.resume();
        setStage('speaking');
        setAudioLevel(0.35);
        const u = new SpeechSynthesisUtterance(fallbackText);
        u.lang = language === 'te' ? 'te-IN' : 'en-IN';
        if (match) u.voice = match;
        u.rate = 0.96;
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
    unlockAudioPlayback();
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
      setErrorMsg(e.message || 'Could not start AI voice session.');
    }
  };

  const pauseAndCloseUi = async () => {
    cleanupMedia();
    setRecording(false);
    if (sessionId) {
      await apiFetch(`/api/voice/session/${sessionId}/close`, { method: 'POST' }).catch(() => {});
      pushToast('Session paused — your chat & bids are safely saved!', 'info');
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
    fd.append('language', language);
    fd.append('file', blob, 'speech.webm');
    try {
      const res = await apiFetch('/api/voice/audio-turn', { method: 'POST', body: fd });
      if (res.mode === 'error' || res.mode === 'missing_credentials') {
        setErrorMsg(res.error || 'Could not process audio.');
        setStage('connection_failed');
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
      await playTtsResponse(res.tts, res.reply, (res.stage as AgentStage) || 'idle');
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
    unlockAudioPlayback();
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
    if (ttsAudioRef.current) {
      ttsAudioRef.current.pause();
      ttsAudioRef.current.currentTime = 0;
    }
    window.speechSynthesis?.cancel?.();
    setErrorMsg('');
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      micStreamRef.current = stream;
      if (muted) stream.getAudioTracks().forEach((t) => (t.enabled = false));
      const mimeType = MediaRecorder.isTypeSupported('audio/webm;codecs=opus')
        ? 'audio/webm;codecs=opus'
        : MediaRecorder.isTypeSupported('audio/webm')
        ? 'audio/webm'
        : '';
      const recorder = mimeType ? new MediaRecorder(stream, { mimeType }) : new MediaRecorder(stream);
      chunksRef.current = [];
      recorder.ondataavailable = (evt) => { if (evt.data.size > 0) chunksRef.current.push(evt.data); };
      recorder.onstop = () => {
        const blob = new Blob(chunksRef.current, { type: mimeType || 'audio/webm' });
        if (blob.size > 1200) sendRecordedAudio(blob);
        else {
          setErrorMsg('Speak for at least 2 seconds, then tap Stop!');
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
      setErrorMsg('Please allow microphone access in your browser address bar and try again.');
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
        body: JSON.stringify({ session_id: sessionId, message: msg, with_tts: !ttsMuted, language }),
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

  const handleLanguageToggle = async () => {
    const next: 'te' | 'en' = language === 'te' ? 'en' : 'te';
    setLanguage(next);
    // Stop any audio currently playing in the old language
    if (ttsAudioRef.current) {
      ttsAudioRef.current.pause();
      ttsAudioRef.current.currentTime = 0;
    }
    window.speechSynthesis?.cancel?.();
    if (stage === 'speaking') setStage('idle');
    if (sessionId) {
      await apiFetch(`/api/voice/session/${sessionId}/language`, {
        method: 'POST',
        body: JSON.stringify({ language: next }),
      }).catch(() => {});
    }
  };

  // Compute REAL workflow progress step (1..5) from actual DB state
  const stepGroup = isFpoMode ? JOURNEY_STEPS.fpo : isBuyerMode ? JOURNEY_STEPS.buyer : JOURNEY_STEPS.farmer;
  const stepList = language === 'te' ? stepGroup.te : stepGroup.en;
  const activeStep = extracted.deal_id
    ? 5
    : auctionData?.rankings?.length > 0
    ? 4
    : auctionData || recommendations?.recommended_buyers?.length > 0
    ? 3
    : extracted.quantity_kg
    ? 2
    : 1;

  // Map real agent stage to RythuBot state
  const matchedBuyerCount = recommendations?.recommended_buyers?.length || 0;
  const botState: RythuBotVoiceState =
    stage === 'connection_failed'
      ? 'error'
      : stage === 'deal_confirmed'
      ? 'deal_confirmed'
      : recording || stage === 'listening'
      ? 'listening'
      : stage === 'speaking'
      ? 'speaking'
      : stage === 'processing' || stage === 'connecting'
      ? 'thinking'
      : stage === 'contacting_buyers'
      ? 'searching_buyers'
      : stage === 'negotiating'
      ? 'negotiating'
      : auctionData?.rankings?.length > 0
      ? 'bid_received'
      : matchedBuyerCount > 0
      ? 'buyers_found'
      : !sessionId
      ? 'greeting'
      : 'idle';

  const defaultGreeting =
    language === 'te'
      ? isFpoMode
        ? 'నమస్కారం! నేను మీ FPO రైతుసారథిని. మీ ఉమ్మడి పంట నిల్వల గురించి అడగండి!'
        : isBuyerMode
        ? 'నమస్కారం! మీకు ఏ పంట కావాలో చెబితే, సరిపోయే రైతులు మరియు FPO ప్రతిపాదనలను చూపిస్తాను.'
        : 'నమస్కారం రైతన్న! నేను మీ రైతుసారథిని. ఈరోజు మీరు ఏ పంటను అమ్మాలనుకుంటున్నారు?'
      : isFpoMode
      ? 'Namaskaram! I am RythuSaarathi, your FPO assistant. Ask about collective inventory or match bulk buyers!'
      : isBuyerMode
      ? 'Namaskaram! Tell me what crop and quantity you want to buy, and I will find matching proposals!'
      : 'Namaskaram! I am RythuSaarathi. Tell me which crop you would like to sell today!';

  // If the user has NOT spoken yet, always display the greeting in the currently toggled language!
  const hasUserTurn = transcript.some((m) => m.speaker === 'user');
  const rawLatestAi = [...transcript].reverse().find((m) => m.speaker === 'ai')?.text;
  const latestAiMessage = hasUserTurn && rawLatestAi ? sanitizeBrandText(rawLatestAi) : defaultGreeting;

  const chips = [
    extracted.crop_name ? { label: 'Crop', value: extracted.crop_name } : null,
    extracted.variety_name ? { label: 'Variety', value: extracted.variety_name } : null,
    extracted.quantity_kg ? { label: 'Qty', value: formatKg(extracted.quantity_kg) } : null,
    extracted.expected_price_per_kg ? { label: 'Target', value: `${formatINR(extracted.expected_price_per_kg)}/kg` } : null,
    extracted.village ? { label: 'Area', value: extracted.village } : null,
  ].filter(Boolean) as Array<{ label: string; value: string }>;

  return (
    <div className="flex min-h-screen flex-col bg-[#FFF9EC] text-[#283B2A]">
      <audio ref={ttsAudioRef} playsInline preload="auto" className="hidden" />

      {/* MINIMAL, BRIGHT, CHARACTER-FIRST HEADER */}
      <header className="sticky top-0 z-30 border-b-2 border-[#D4E3C3] bg-white/95 backdrop-blur-sm">
        <div className="mx-auto flex h-16 max-w-5xl items-center justify-between gap-3 px-4">
          <Link
            to={backRoute}
            className="inline-flex items-center gap-1.5 rounded-xl border-2 border-[#D4E3C3] bg-white px-3 py-1.5 text-xs font-extrabold text-[#5F705D] hover:bg-[#FFF9EC] hover:text-[#283B2A]"
          >
            <ArrowLeft className="h-4 w-4" />
            <span className="hidden sm:inline">Back</span>
          </Link>

          {/* Guided 5-Stage Agricultural Progress Bar */}
          <div className="flex flex-1 max-w-md flex-col items-center gap-1">
            <div className="flex w-full items-center gap-1.5">
              {stepList.map((label, idx) => {
                const stepNum = idx + 1;
                const done = stepNum < activeStep;
                const cur = stepNum === activeStep;
                return (
                  <div
                    key={label}
                    title={label}
                    className={`h-3 flex-1 rounded-full transition-all ${
                      done
                        ? 'bg-[#76B947]'
                        : cur
                        ? isBuyerMode
                          ? 'bg-[#69C9E8]'
                          : isFpoMode
                          ? 'bg-[#E88B59]'
                          : 'bg-[#F4C95D]'
                        : 'bg-[#E8F2DC]'
                    }`}
                  />
                );
              })}
            </div>
          <span className="text-[11px] font-extrabold text-[#5F705D]">
            {language === 'te'
              ? `${isFpoMode ? 'FPO రైతుసారథి' : isBuyerMode ? 'బయ్యర్ రైతుసారథి' : 'రైతు రైతుసారథి'} • దశ ${activeStep}: ${stepList[activeStep - 1]}`
              : `${isFpoMode ? 'FPO RythuSaarathi' : isBuyerMode ? 'Buyer RythuSaarathi' : 'Farmer RythuSaarathi'} • Step ${activeStep}: ${stepList[activeStep - 1]}`}
          </span>
          </div>

          <button
            type="button"
            onClick={handleLanguageToggle}
            aria-label="Toggle language"
            className="inline-flex items-center gap-1.5 rounded-xl border-2 border-[#D4E3C3] bg-[#FFF9EC] px-3 py-1.5 text-xs font-extrabold text-[#283B2A] hover:bg-[#E8F2DC]"
          >
            <Globe className="h-3.5 w-3.5 text-[#367C39]" />
            {language === 'te' ? 'EN' : 'తెలుగు'}
          </button>
        </div>
      </header>

      {/* MAIN BRIGHT CONVERSATION STAGE */}
      <main className="mx-auto flex w-full max-w-4xl flex-1 flex-col items-center justify-center px-4 py-6 sm:py-8">
        {/* RythuBot + Speech Bubble */}
        <div className="flex w-full flex-col items-center gap-5 sm:flex-row sm:items-center sm:justify-center sm:gap-8">
          <div className="shrink-0">
            <RythuBotCharacter
              state={botState}
              variant={mascotVariant}
              audioLevel={audioLevel}
              badgeCount={matchedBuyerCount > 0 ? matchedBuyerCount : undefined}
              size="lg"
            />
          </div>

          <RythuBotSpeechBubble
            className="w-full max-w-lg"
            badgeLabel={language === 'te' ? STAGE_LABELS[stage].te : STAGE_LABELS[stage].en}
            badgeClass={
              isFpoMode
                ? 'bg-[#FDEEE5] text-[#C46838]'
                : isBuyerMode
                ? 'bg-[#E6F6FC] text-[#2881A1]'
                : 'bg-[#E8F2DC] text-[#367C39]'
            }
            extraBadge={
              unreadCount > 0 ? (
                <span className="rounded-full bg-[#F4C95D] px-2.5 py-0.5 text-[11px] font-extrabold text-[#283B2A]">
                  {unreadCount} new bid!
                </span>
              ) : undefined
            }
          >
            <p className={`text-lg font-bold leading-snug text-[#283B2A] sm:text-xl ${language === 'te' ? 'telugu-text' : ''}`}>
              {latestAiMessage}
            </p>
            <div className="mt-3">
              <AudioWaveformBars level={audioLevel} active={recording || stage === 'speaking'} />
            </div>
          </RythuBotSpeechBubble>
        </div>

        {/* Friendly Error Banner */}
        {errorMsg && (
          <div className="mt-5 flex w-full max-w-xl items-center gap-2 rounded-2xl border-2 border-[#D9534F] bg-[#FDECEC] px-4 py-3 text-sm font-bold text-[#8C2623]">
            <AlertCircle className="h-5 w-5 shrink-0" />
            <span className="flex-1">{errorMsg}</span>
            <button onClick={() => setErrorMsg('')} className="underline">OK</button>
          </div>
        )}

        {/* PRIMARY TACTILE VOICE CONTROLS */}
        <div className="mt-7 flex flex-wrap items-center justify-center gap-3">
          {!sessionId ? (
            <>
              <Button size="lg" variant={isBuyerMode ? 'blue' : isFpoMode ? 'purple' : 'primary'} onClick={() => startConversation(false)} className="px-10 text-lg">
                <Mic className="h-6 w-6" />
                {hasResumable
                  ? (language === 'te' ? 'రైతుసారథితో కొనసాగించండి' : 'RESUME WITH RYTHUSAARATHI')
                  : (language === 'te' ? 'మాట్లాడటం ప్రారంభించండి' : 'START TALKING')}
              </Button>
              {!isBuyerMode && hasResumable && (
                <Button size="md" variant="outline" onClick={() => startConversation(true)}>
                  {language === 'te' ? 'కొత్తగా ప్రారంభించండి' : 'Start Fresh'}
                </Button>
              )}
            </>
          ) : (
            <>
              <Button
                size="lg"
                variant={recording ? 'amber' : isBuyerMode ? 'blue' : isFpoMode ? 'purple' : 'primary'}
                onClick={toggleRecording}
                disabled={stage === 'processing'}
                className="px-9 text-base sm:text-lg"
              >
                {recording ? <MicOff className="h-6 w-6" /> : <Mic className="h-6 w-6" />}
                {recording
                  ? (language === 'te' ? 'ఆపి పంపండి' : 'STOP & SEND')
                  : (language === 'te' ? 'మాట్లాడటానికి నొక్కండి' : 'TAP TO SPEAK')}
              </Button>
              <Button variant="outline" size="md" onClick={() => { setMuted((m) => !m); micStreamRef.current?.getAudioTracks().forEach((t) => (t.enabled = muted)); }} aria-label="Mute or unmute mic">
                {muted ? <MicOff className="h-4 w-4 text-[#D9534F]" /> : <Mic className="h-4 w-4" />}
              </Button>
              <Button variant="outline" size="md" onClick={() => setTtsMuted((m) => !m)} aria-label="Toggle AI speaker">
                {ttsMuted ? <VolumeX className="h-4 w-4" /> : <Volume2 className="h-4 w-4 text-[#3FA3C6]" />}
              </Button>
              <Button variant="outline" size="md" onClick={pauseAndCloseUi} title="Save and pause">
                <Pause className="h-4 w-4" /> {language === 'te' ? 'ఆపండి' : 'Pause'}
              </Button>
              {stage === 'connection_failed' && (
                <Button variant="outline" size="md" onClick={() => startConversation(false)}>
                  <RotateCcw className="h-4 w-4" /> {language === 'te' ? 'మళ్ళీ ప్రయత్నించండి' : 'Retry'}
                </Button>
              )}
            </>
          )}
        </div>

        {/* Optional quiet type-to-reply input */}
        {sessionId && (
          <form onSubmit={sendTextFallback} className="mt-4 flex w-full max-w-lg items-center gap-2">
            <input
              value={fallbackInput}
              onChange={(e) => setFallbackInput(e.target.value)}
              placeholder={language === 'te' ? 'మైక్ లేకపోతే ఇక్కడ టైప్ చేయండి...' : 'No mic? Type your message here...'}
              className="flex-1 rounded-2xl border-2 border-[#D4E3C3] bg-white px-4 py-2.5 text-sm font-semibold focus:border-[#76B947]"
            />
            <Button type="submit" size="md" variant="primary" disabled={!fallbackInput.trim() || stage === 'processing'}>
              <Send className="h-4 w-4" />
            </Button>
          </form>
        )}

        {/* COMPACT EXTRACTED DETAILS PILLS */}
        {chips.length > 0 && (
          <div className="mt-6 flex flex-wrap justify-center gap-2">
            {chips.map((c) => (
              <span key={c.label} className="rounded-full border-2 border-[#D4E3C3] bg-white px-3.5 py-1 text-xs font-extrabold text-[#283B2A]">
                <span className="text-[#5F705D]">{c.label}: </span>{c.value}
              </span>
            ))}
          </div>
        )}

        {extracted.deal_id && (
          <Link to={`/conference/${extracted.deal_id}`} className="mt-5">
            <Button size="lg" variant="amber">
              Open 3-Way Call Room ({extracted.deal_token_code}) →
            </Button>
          </Link>
        )}

        {/* CONTEXTUAL CARDS: FPO Inventory / Buyer Matches / Live Auction */}
        <div className="mt-7 grid w-full max-w-4xl gap-4 sm:grid-cols-2">
          {isFpoMode && fpoInventory.length > 0 && (
            <div className="rounded-2xl border-2 border-[#E88B59] bg-[#FDEEE5]/70 p-4">
              <p className="font-display text-sm font-bold text-[#9C4C22]">Your FPO Collective Inventory</p>
              <div className="mt-2 space-y-2 text-xs">
                {fpoInventory.map((g: any, idx: number) => (
                  <div key={idx} className="flex items-center justify-between rounded-xl bg-white px-3 py-2 font-bold">
                    <span>{g.crop_name} — {g.variety_name || 'Standard'} ({g.contributing_farmers_count} farmers)</span>
                    <span className="text-[#C46838] tabular-nums">{formatKg(g.total_authorised_kg || 0)}</span>
                  </div>
                ))}
              </div>
            </div>
          )}

          {!isBuyerMode && recommendations?.recommended_buyers?.length > 0 && (
            <div className="rounded-2xl border-2 border-[#76B947] bg-[#E8F2DC]/80 p-4">
              <p className="font-display text-sm font-bold text-[#367C39]">
                {recommendations.recommended_buyers.length} Matching Buyer(s) Found!
              </p>
              <div className="mt-2 space-y-2">
                {recommendations.recommended_buyers.map((b: any) => (
                  <div key={b.buyer_id} className="flex items-center justify-between gap-2 rounded-xl bg-white p-2.5 text-xs">
                    <div className="min-w-0">
                      <p className="truncate font-extrabold text-[#283B2A]">{b.business_name}</p>
                      <p className="text-[#5F705D]">{b.required_crop} • {formatKg(b.purchase_capacity_kg)}</p>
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
                            pushToast(`Sent to ${b.business_name}!`, 'success');
                            const snap = sessionId ? await apiFetch(`/api/voice/session/${sessionId}`).catch(() => null) : null;
                            if (snap?.recommendations) setRecommendations(snap.recommendations);
                            if (snap?.auction) setAuctionData(snap.auction);
                          } catch (err: any) {
                            pushToast(err.message, 'error');
                          }
                        }}
                      >
                        Send
                      </Button>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}

          {auctionData && (
            <div className="rounded-2xl border-2 border-[#69C9E8] bg-[#E6F6FC]/80 p-4">
              <div className="flex items-center justify-between">
                <span className="inline-flex items-center gap-1.5 font-display text-sm font-bold text-[#2881A1]">
                  <Gavel className="h-4 w-4" /> {auctionData.auction_code}
                </span>
                <StatusBadge status={auctionData.status} />
              </div>
              <div className="mt-2 space-y-1.5 text-xs">
                {(auctionData.matched_buyers || []).map((b: any) => (
                  <div key={b.buyer_id} className="flex items-center justify-between rounded-xl bg-white px-3 py-2">
                    <span className="truncate font-bold text-[#283B2A]">{b.name}</span>
                    <Link to={`/voice/buyer/${auctionData.id}/${b.buyer_id}`} target="_blank" className="inline-flex items-center gap-1 font-extrabold text-[#2881A1] hover:underline">
                      Buyer Voice <ExternalLink className="h-3 w-3" />
                    </Link>
                  </div>
                ))}
                {(auctionData.rankings || []).map((r: any) => (
                  <div key={r.bid_id} className="flex justify-between rounded-xl bg-[#FFF6DC] px-3 py-1.5 font-extrabold text-[#283B2A]">
                    <span>#{r.rank} {r.buyer_name}</span>
                    <span className="tabular-nums">{formatINR(r.net_amount)}</span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>

        {/* COLLAPSIBLE CONVERSATION HISTORY & DEMO DIAGNOSTICS */}
        <div className="mt-8 flex flex-wrap justify-center gap-3">
          {transcript.length > 0 && (
            <button
              type="button"
              onClick={() => setShowHistory((v) => !v)}
              className="inline-flex items-center gap-1.5 rounded-full border-2 border-[#D4E3C3] bg-white px-4 py-1.5 text-xs font-extrabold text-[#5F705D] hover:text-[#283B2A]"
            >
              <MessageSquare className="h-3.5 w-3.5" />
              {language === 'te' ? `సంభాషణ చరిత్ర (${transcript.length})` : `Chat History (${transcript.length})`}
              {showHistory ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
            </button>
          )}
          <button
            type="button"
            onClick={() => setShowDiag((v) => !v)}
            className="inline-flex items-center gap-1.5 rounded-full border-2 border-[#D4E3C3] bg-white px-4 py-1.5 text-xs font-extrabold text-[#5F705D] hover:text-[#283B2A]"
          >
            <Settings2 className="h-3.5 w-3.5" />
            {language === 'te' ? 'డయాగ్నస్టిక్స్' : 'Demo Diagnostics'}
            {showDiag ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
          </button>
        </div>

        {showHistory && (
          <div className="mt-4 max-h-64 w-full max-w-2xl space-y-2 overflow-y-auto rounded-2xl border-2 border-[#D4E3C3] bg-white p-4">
            {transcript.map((m, idx) => (
              <div key={idx} className={`flex ${m.speaker === 'user' ? 'justify-end' : 'justify-start'}`}>
                <div
                  className={`max-w-[85%] rounded-2xl px-4 py-2.5 text-sm font-semibold telugu-text ${
                    m.speaker === 'user'
                      ? 'bg-[#69C9E8] text-[#15251F]'
                      : 'border-2 border-[#D4E3C3] bg-[#FFF9EC] text-[#283B2A]'
                  }`}
                >
                  {sanitizeBrandText(m.text)}
                </div>
              </div>
            ))}
            <div ref={endRef} />
          </div>
        )}

        {showDiag && (
          <div className="mt-3 w-full max-w-2xl rounded-2xl border-2 border-[#D4E3C3] bg-white p-4 text-xs text-[#5F705D]">
            <p className="font-extrabold text-[#283B2A]">Developer / Demo Diagnostics</p>
            <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 font-mono text-[11px]">
              <span>Session: {sessionCode || '—'}</span>
              <span>Sync: {wsConnected ? 'connected' : 'reconnecting'}</span>
              <span>STT: {engines.stt}</span>
              <span>LLM: {engines.llm}</span>
              <span>TTS: {engines.tts}</span>
            </div>
            {toolLog.length > 0 && (
              <div className="mt-2 border-t border-[#E8F2DC] pt-2 font-mono text-[10px]">
                {toolLog.slice(0, 5).map((t, i) => (
                  <div key={i}>• {t.name}({JSON.stringify(t.args).slice(0, 60)})</div>
                ))}
              </div>
            )}
          </div>
        )}
      </main>
    </div>
  );
};
