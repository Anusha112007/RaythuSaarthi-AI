import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { Room, RoomEvent, Track } from 'livekit-client';
import {
  Activity,
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Clock,
  Download,
  Edit3,
  Laptop,
  LogOut,
  Mic,
  MicOff,
  PhoneOff,
  Radio,
  Send,
  ShieldCheck,
  Sparkles,
  Users,
  Volume2,
  VolumeX,
} from 'lucide-react';
import { VoiceOrb, AgentStage, AudioWaveformBars } from '../components/VoiceOrb';
import { RythuBotCelebration } from '../components/RythuBot';
import { Button, Card, StatusBadge } from '../components/UI';
import { useApp } from '../contexts/AppContext';
import { apiFetch, API_BASE, downloadPdfWithAuth, formatINR, formatKg, getToken } from '../services/api';
import { ConferenceMessage, ConferenceRoomData } from '../types';

function formatDuration(totalSec: number): string {
  const m = Math.floor(totalSec / 60);
  const s = totalSec % 60;
  return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
}

export const ConferenceRoomPage: React.FC = () => {
  const { dealId: routeParam } = useParams(); // accepts conference_id, conference_code, OR deal_id
  const navigate = useNavigate();
  const { user, lang, setLang, pushToast } = useApp();

  const [conf, setConf] = useState<ConferenceRoomData | null>(null);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState('');
  const [wsConnected, setWsConnected] = useState(false);

  // Mode B (Single Laptop Demo Mode) active microphone speaker role
  const [activeRole, setActiveRole] = useState<'farmer' | 'buyer'>(
    user?.role === 'buyer' ? 'buyer' : 'farmer'
  );
  // Real WebRTC state
  const [rtcJoined, setRtcJoined] = useState(false);
  const [rtcMuted, setRtcMuted] = useState(false);
  const [rtcParticipants, setRtcParticipants] = useState<Array<{ identity: string; name: string; speaking: boolean }>>([]);
  const [remoteAudioTracks, setRemoteAudioTracks] = useState(0);
  const [localMicTrackOk, setLocalMicTrackOk] = useState(false);

  // Audio capture / AI speaking / TTS state
  const [recording, setRecording] = useState(false);
  const [processing, setProcessing] = useState(false);
  const [aiSpeaking, setAiSpeaking] = useState(false);
  const [audioOutputOn, setAudioOutputOn] = useState(true);
  const [audioLevel, setAudioLevel] = useState(0);
  const [textDraft, setTextDraft] = useState('');
  const language = lang;
  const setLanguage = setLang;
  const [ackInspection, setAckInspection] = useState(true);
  const [elapsedSec, setElapsedSec] = useState(0);
  const [diagOpen, setDiagOpen] = useState(false);

  // Term editor state
  const [editingTerms, setEditingTerms] = useState(false);
  const [termPrice, setTermPrice] = useState('');
  const [termQty, setTermQty] = useState('');
  const [termTransport, setTermTransport] = useState('');
  const [termOther, setTermOther] = useState('');
  const [termPayHours, setTermPayHours] = useState('48');
  const [termInspection, setTermInspection] = useState('');

  // Diagnostics telemetry (strictly factual — never inferred!)
  const [diag, setDiag] = useState({
    micCaptureStatus: 'idle',
    sttStatus: 'idle',
    lastRecognisedSpeaker: '-',
    lastTranscript: '-',
    llmStatus: 'idle',
    ttsStatus: 'idle',
    lastError: '-',
  });

  const roomRef = useRef<Room | null>(null);
  const remoteAudioBoxRef = useRef<HTMLDivElement | null>(null);
  const ttsAudioRef = useRef<HTMLAudioElement | null>(null);
  const wsRef = useRef<WebSocket | null>(null);
  const mediaRecRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const rafRef = useRef<number | null>(null);
  const audioCtxRef = useRef<AudioContext | null>(null);
  const transcriptEndRef = useRef<HTMLDivElement | null>(null);

  const appendUniqueMessage = useCallback((msg: ConferenceMessage) => {
    setConf((prev) => {
      if (!prev) return prev;
      if (prev.messages.some((m) => m.id === msg.id || (msg.client_message_id && m.client_message_id === msg.client_message_id))) {
        return prev;
      }
      return { ...prev, messages: [...prev.messages, msg] };
    });
  }, []);

  const loadConference = useCallback(async () => {
    if (!routeParam) return;
    try {
      setErrorMsg('');
      const data: ConferenceRoomData = await apiFetch(`/api/conferences/${routeParam}`);
      if (data.seller_type === 'FPO' && user?.role === 'farmer') {
        setConf(null);
        setErrorMsg('This conference call is strictly between the FPO Representative and the Buyer. Member farmers are not connected to FPO calls.');
        return;
      }
      setConf(data);
      const t = data.proposed_terms || {};
      setTermPrice(String(t.latest_price_per_kg ?? ''));
      setTermQty(String(t.quantity_kg ?? ''));
      setTermTransport(String(t.transport_deduction ?? 0));
      setTermOther(String(t.other_deductions ?? 0));
      setTermPayHours(String(t.payment_deadline_hours ?? 48));
      setTermInspection(String(t.inspection_conditions ?? ''));
    } catch (e: any) {
      setErrorMsg(e.message || 'Conference room could not be loaded.');
    } finally {
      setLoading(false);
    }
  }, [routeParam]);

  useEffect(() => {
    loadConference();
  }, [loadConference]);

  // Call duration timer based on conference created_at / active state
  useEffect(() => {
    if (!conf || conf.status === 'ended') return;
    const t0 = conf.created_at ? new Date(conf.created_at).getTime() : Date.now();
    const tick = () => setElapsedSec(Math.max(0, Math.floor((Date.now() - t0) / 1000)));
    tick();
    const id = window.setInterval(tick, 1000);
    return () => window.clearInterval(id);
  }, [conf?.created_at, conf?.status]);

  // Auto-scroll shared transcript
  useEffect(() => {
    transcriptEndRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' });
  }, [conf?.messages.length]);

  // Real-time conference WebSocket room subscription + reconnect recovery
  useEffect(() => {
    if (!conf?.id) return;
    let alive = true;
    const wsBase = API_BASE
      ? API_BASE.replace(/^http/, 'ws')
      : `${window.location.protocol === 'https:' ? 'wss' : 'ws'}://${window.location.host}`;
    const wsUrl = `${wsBase}/ws/conferences/${conf.id}`;

    const connect = () => {
      if (!alive) return;
      const ws = new WebSocket(wsUrl);
      wsRef.current = ws;
      ws.onopen = () => {
        if (alive) setWsConnected(true);
      };
      ws.onclose = () => {
        if (alive) {
          setWsConnected(false);
          window.setTimeout(connect, 2500);
        }
      };
      ws.onerror = () => {
        if (alive) setWsConnected(false);
      };
      ws.onmessage = (ev) => {
        try {
          const parsed = JSON.parse(ev.data);
          if (parsed.event === 'conference.message' && parsed.data) {
            appendUniqueMessage(parsed.data as ConferenceMessage);
          } else if (parsed.event === 'conference.terms_updated' && parsed.data) {
            setConf((prev) =>
              prev
                ? {
                    ...prev,
                    proposed_terms: parsed.data.proposed_terms,
                    farmer_confirmed_at: parsed.data.invalidated_confirmations ? null : prev.farmer_confirmed_at,
                    buyer_confirmed_at: parsed.data.invalidated_confirmations ? null : prev.buyer_confirmed_at,
                  }
                : prev
            );
            if (parsed.data.invalidated_confirmations) {
              pushToast('Terms updated — previous confirmations cleared. Both parties must re-confirm.', 'info');
            }
          } else if (parsed.event === 'conference.confirmed' && parsed.data) {
            setConf(parsed.data as ConferenceRoomData);
          } else if (parsed.event === 'conference.mode_changed' && parsed.data) {
            setConf((prev) => (prev ? { ...prev, conference_mode: parsed.data.conference_mode } : prev));
          } else if (parsed.event === 'conference.participant_updated' && parsed.data) {
            setConf((prev) =>
              prev
                ? {
                    ...prev,
                    participants: {
                      ...prev.participants,
                      farmer: { ...prev.participants.farmer, joined_at: parsed.data.farmer_joined_at ?? prev.participants.farmer.joined_at },
                      buyer: { ...prev.participants.buyer, joined_at: parsed.data.buyer_joined_at ?? prev.participants.buyer.joined_at },
                    },
                  }
                : prev
            );
          } else if (parsed.event === 'conference.ended') {
            setConf((prev) => (prev ? { ...prev, status: 'ended', ended_at: parsed.data?.ended_at } : prev));
          }
        } catch {
          // ignore malformed frame
        }
      };
    };

    connect();
    return () => {
      alive = false;
      if (wsRef.current) {
        wsRef.current.onclose = null;
        wsRef.current.onerror = null;
        wsRef.current.close();
        wsRef.current = null;
      }
    };
  }, [conf?.id, appendUniqueMessage, pushToast]);

  // Cleanup LiveKit & mic on unmount
  useEffect(() => {
    return () => {
      roomRef.current?.disconnect();
      streamRef.current?.getTracks().forEach((t) => t.stop());
      if (rafRef.current) cancelAnimationFrame(rafRef.current);
      audioCtxRef.current?.close().catch(() => {});
      if ('speechSynthesis' in window) window.speechSynthesis.cancel();
    };
  }, []);

  const stopAiSpeech = () => {
    if (ttsAudioRef.current) {
      ttsAudioRef.current.pause();
      ttsAudioRef.current.currentTime = 0;
    }
    if ('speechSynthesis' in window) window.speechSynthesis.cancel();
    setAiSpeaking(false);
  };

  // Play real backend TTS audio (or honest browser Web Speech fallback if server TTS quota hit)
  const playAiVoice = useCallback(
    (text: string, ttsPayload?: { mode?: string; engine?: string; audio_base64?: string | null; mime_type?: string } | null) => {
      if (!audioOutputOn || !text) {
        setDiag((d) => ({ ...d, ttsStatus: audioOutputOn ? 'skipped (empty)' : 'muted by user' }));
        return;
      }
      stopAiSpeech();
      // Pause demo mic while AI speaks so speaker output is never transcribed back!
      if (mediaRecRef.current && mediaRecRef.current.state === 'recording') {
        mediaRecRef.current.stop();
        setRecording(false);
      }

      if (ttsPayload?.audio_base64 && ttsAudioRef.current) {
        setAiSpeaking(true);
        setDiag((d) => ({ ...d, ttsStatus: `playing (${ttsPayload.engine || 'server'})` }));
        const el = ttsAudioRef.current;
        el.src = `data:${ttsPayload.mime_type || 'audio/wav'};base64,${ttsPayload.audio_base64}`;
        el.onended = () => {
          setAiSpeaking(false);
          setDiag((d) => ({ ...d, ttsStatus: `played (${ttsPayload.engine || 'server'})` }));
        };
        el.onerror = () => {
          setAiSpeaking(false);
          setDiag((d) => ({ ...d, ttsStatus: 'audio playback error' }));
        };
        el.play().catch((err) => {
          setAiSpeaking(false);
          setDiag((d) => ({ ...d, ttsStatus: `autoplay blocked: ${err.message}` }));
        });
        return;
      }

      if ('speechSynthesis' in window) {
        const wantPrefix = language === 'te' ? 'te' : 'en';
        const voices = window.speechSynthesis.getVoices();
        const match =
          voices.find((v) => v.lang.toLowerCase() === (language === 'te' ? 'te-in' : 'en-in')) ||
          voices.find((v) => v.lang.toLowerCase().startsWith(wantPrefix));
        if (language === 'te' && !match) {
          setDiag((d) => ({ ...d, ttsStatus: 'no Telugu OS voice installed (server TTS unavailable)' }));
          return;
        }
        window.speechSynthesis.cancel();
        window.speechSynthesis.resume();
        const utter = new SpeechSynthesisUtterance(text);
        utter.lang = language === 'te' ? 'te-IN' : 'en-IN';
        if (match) utter.voice = match;
        utter.rate = 0.96;
        utter.onstart = () => {
          setAiSpeaking(true);
          setDiag((d) => ({ ...d, ttsStatus: 'playing (browser speech fallback)' }));
        };
        utter.onend = () => {
          setAiSpeaking(false);
          setDiag((d) => ({ ...d, ttsStatus: 'played (browser speech fallback)' }));
        };
        utter.onerror = () => {
          setAiSpeaking(false);
          setDiag((d) => ({ ...d, ttsStatus: 'browser TTS unavailable' }));
        };
        window.speechSynthesis.speak(utter);
      } else {
        setDiag((d) => ({ ...d, ttsStatus: 'no TTS available' }));
      }
    },
    [audioOutputOn, language]
  );

  // Switch between Mode A (Real Multi-Participant) and Mode B (Single Laptop Demo)
  const handleModeSwitch = async (nextMode: 'real' | 'single_laptop_demo') => {
    if (!conf || conf.conference_mode === nextMode) return;
    if (rtcJoined) {
      roomRef.current?.disconnect();
      roomRef.current = null;
      setRtcJoined(false);
      setRtcParticipants([]);
      setRemoteAudioTracks(0);
      setLocalMicTrackOk(false);
    }
    try {
      const updated = await apiFetch(`/api/conferences/${conf.id}/mode`, {
        method: 'POST',
        body: JSON.stringify({ conference_mode: nextMode }),
      });
      setConf(updated);
      pushToast(
        nextMode === 'single_laptop_demo'
          ? 'Switched to Single Laptop Demo Mode (one presenter, role-tagged mic).'
          : 'Switched to Real Multi-Participant WebRTC Mode.',
        'info'
      );
    } catch (e: any) {
      pushToast(e.message || 'Mode switch failed', 'error');
    }
  };

  // Mode A: Join Real LiveKit WebRTC Shared Audio Room
  const joinRealRoom = async () => {
    if (!conf) return;
    const roleToJoin: 'farmer' | 'buyer' =
      user?.role === 'buyer' ? 'buyer' : user?.role === 'farmer' ? 'farmer' : activeRole;
    setErrorMsg('');
    setDiag((d) => ({ ...d, micCaptureStatus: 'connecting LiveKit...' }));
    try {
      const tok = await apiFetch(`/api/conferences/${conf.id}/token`, {
        method: 'POST',
        body: JSON.stringify({
          role: roleToJoin,
          display_name: user?.full_name || (roleToJoin === 'farmer' ? conf.participants.farmer.name : conf.participants.buyer.name),
        }),
      });
      if (tok.mode !== 'live' || !tok.token || !tok.url) {
        setErrorMsg(tok.notice || 'LiveKit credentials missing. Switch to Single Laptop Demo Mode or configure LIVEKIT_* keys.');
        setDiag((d) => ({ ...d, lastError: tok.notice || 'LiveKit unconfigured', micCaptureStatus: 'failed' }));
        return;
      }

      const room = new Room({ adaptiveStream: true, dynacast: true });
      const syncParts = () => {
        const activeIds = new Set(room.activeSpeakers.map((s) => s.identity));
        const list = [
          {
            identity: room.localParticipant.identity,
            name: room.localParticipant.name || roleToJoin,
            speaking: activeIds.has(room.localParticipant.identity),
          },
          ...Array.from(room.remoteParticipants.values()).map((p) => ({
            identity: p.identity,
            name: p.name || p.identity,
            speaking: activeIds.has(p.identity),
          })),
        ];
        setRtcParticipants(list);
      };

      room.on(RoomEvent.ParticipantConnected, syncParts);
      room.on(RoomEvent.ParticipantDisconnected, syncParts);
      room.on(RoomEvent.ActiveSpeakersChanged, (speakers) => {
        syncParts();
        const maxLvl = speakers.reduce((m, s) => Math.max(m, s.audioLevel || 0), 0);
        setAudioLevel(Math.min(1, maxLvl * 1.8));
      });
      room.on(RoomEvent.TrackSubscribed, (track) => {
        if (track.kind === Track.Kind.Audio && remoteAudioBoxRef.current) {
          const el = track.attach();
          el.autoplay = true;
          remoteAudioBoxRef.current.appendChild(el);
          setRemoteAudioTracks((c) => c + 1);
        }
      });
      room.on(RoomEvent.TrackUnsubscribed, (track) => {
        if (track.kind === Track.Kind.Audio) {
          track.detach().forEach((el) => el.remove());
          setRemoteAudioTracks((c) => Math.max(0, c - 1));
        }
      });
      room.on(RoomEvent.Disconnected, () => {
        setRtcJoined(false);
        setLocalMicTrackOk(false);
        setRtcParticipants([]);
        setAudioLevel(0);
      });

      await room.connect(tok.url, tok.token);
      await room.localParticipant.setMicrophoneEnabled(true, {
        echoCancellation: true,
        noiseSuppression: true,
        autoGainControl: true,
      });
      roomRef.current = room;
      setRtcJoined(true);
      setLocalMicTrackOk(true);
      setRtcMuted(false);
      syncParts();
      setDiag((d) => ({ ...d, micCaptureStatus: 'LiveKit mic published', lastError: '-' }));
      pushToast(`Connected to LiveKit room: ${tok.room}`, 'success');
    } catch (e: any) {
      const msg = e?.message || 'Could not connect to LiveKit audio room.';
      setErrorMsg(`${msg} Ensure microphone permission is allowed.`);
      setDiag((d) => ({ ...d, micCaptureStatus: 'error', lastError: msg }));
    }
  };

  const leaveCallKeepConference = async () => {
    if (rtcJoined && conf) {
      const roleToLeave: 'farmer' | 'buyer' =
        user?.role === 'buyer' ? 'buyer' : user?.role === 'farmer' ? 'farmer' : activeRole;
      roomRef.current?.disconnect();
      roomRef.current = null;
      setRtcJoined(false);
      setRtcParticipants([]);
      setRemoteAudioTracks(0);
      setLocalMicTrackOk(false);
      await apiFetch(`/api/conferences/${conf.id}/leave?role=${roleToLeave}`, { method: 'POST' }).catch(() => {});
    }
    stopAiSpeech();
    if (mediaRecRef.current && mediaRecRef.current.state === 'recording') mediaRecRef.current.stop();
    setRecording(false);
    pushToast('Left active call. Conference transcript and deal state are preserved.', 'info');
    navigate(user?.role === 'buyer' ? '/buyer' : user?.role === 'farmer' ? '/farmer' : '/live');
  };

  const toggleRtcMute = async () => {
    if (!roomRef.current) return;
    const next = !rtcMuted;
    await roomRef.current.localParticipant.setMicrophoneEnabled(!next);
    setRtcMuted(next);
  };

  // Start / Stop role-tagged microphone capture (used in Single Laptop Demo Mode AND Real Mode AI turn)
  const stopRecordingAndSend = () => {
    if (mediaRecRef.current && mediaRecRef.current.state === 'recording') {
      mediaRecRef.current.stop();
    }
    if (rafRef.current) {
      cancelAnimationFrame(rafRef.current);
      rafRef.current = null;
    }
    setRecording(false);
    setAudioLevel(0);
  };

  const startRecordingForRole = async (role: 'farmer' | 'buyer') => {
    if (!conf || conf.status === 'ended') return;
    stopAiSpeech();
    setErrorMsg('');
    setActiveRole(role);
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      });
      streamRef.current = stream;

      // Real-time AnalyserNode waveform level
      const AudioCtx = window.AudioContext || (window as any).webkitAudioContext;
      const ctx = new AudioCtx();
      audioCtxRef.current = ctx;
      const src = ctx.createMediaStreamSource(stream);
      const analyser = ctx.createAnalyser();
      analyser.fftSize = 256;
      src.connect(analyser);
      const dataArr = new Uint8Array(analyser.frequencyBinCount);
      const loop = () => {
        analyser.getByteFrequencyData(dataArr);
        const avg = dataArr.reduce((a, b) => a + b, 0) / dataArr.length;
        setAudioLevel(Math.min(1, avg / 90));
        rafRef.current = requestAnimationFrame(loop);
      };
      rafRef.current = requestAnimationFrame(loop);

      const mimeType = MediaRecorder.isTypeSupported('audio/webm;codecs=opus')
        ? 'audio/webm;codecs=opus'
        : MediaRecorder.isTypeSupported('audio/webm')
        ? 'audio/webm'
        : '';
      const rec = mimeType ? new MediaRecorder(stream, { mimeType }) : new MediaRecorder(stream);
      chunksRef.current = [];
      rec.ondataavailable = (ev) => {
        if (ev.data.size > 0) chunksRef.current.push(ev.data);
      };
      rec.onstop = async () => {
        stream.getTracks().forEach((t) => t.stop());
        if (rafRef.current) cancelAnimationFrame(rafRef.current);
        setAudioLevel(0);
        audioCtxRef.current?.close().catch(() => {});

        const blob = new Blob(chunksRef.current, { type: rec.mimeType || 'audio/webm' });
        if (blob.size < 1200) {
          const msg = 'Recorded clip was too short. Tap Speak, speak for 2+ seconds, then tap Stop & Send.';
          setErrorMsg(msg);
          setDiag((d) => ({ ...d, micCaptureStatus: 'clip too short', sttStatus: 'skipped', lastError: msg }));
          return;
        }

        setProcessing(true);
        setDiag((d) => ({ ...d, micCaptureStatus: 'captured', sttStatus: 'transcribing...', llmStatus: 'pending' }));
        try {
          const fd = new FormData();
          fd.append('file', blob, 'utterance.webm');
          fd.append('speaker_role', role);
          fd.append('participant_id', role === 'farmer' ? conf.participants.farmer.id : conf.participants.buyer.id);
          fd.append('speaker_name', role === 'farmer' ? conf.participants.farmer.name : conf.participants.buyer.name);
          fd.append('client_message_id', `${conf.id}-${role}-${Date.now()}`);
          fd.append('input_source', conf.conference_mode === 'real' ? 'mic_real' : 'demo_mic');
          fd.append('language', language);
          fd.append('with_tts', audioOutputOn ? 'true' : 'false');

          const token = getToken();
          const res = await fetch(`${API_BASE}/api/conferences/${conf.id}/audio-turn`, {
            method: 'POST',
            headers: token ? { Authorization: `Bearer ${token}` } : {},
            body: fd,
          });
          const data = await res.json();
          if (!res.ok || data.ok === false) {
            const errText = data.error || data.detail || 'Speech recognition failed.';
            setErrorMsg(errText);
            setDiag((d) => ({ ...d, sttStatus: 'error', llmStatus: 'skipped', lastError: errText }));
            return;
          }
          setConf(data.conference as ConferenceRoomData);
          setDiag((d) => ({
            ...d,
            sttStatus: `ok (${data.stt?.engine || 'stt'})`,
            lastRecognisedSpeaker: role.toUpperCase(),
            lastTranscript: data.message?.transcript || '-',
            llmStatus: data.mediator?.should_respond ? `replied (${data.mediator?.engine})` : `listening (${data.mediator?.engine})`,
            lastError: '-',
          }));
          if (data.ai_message?.transcript) {
            playAiVoice(data.ai_message.transcript, data.tts);
          }
          if (data.mediator?.invalidated_confirmations) {
            pushToast('Terms changed — prior confirmations were reset.', 'info');
          }
        } catch (err: any) {
          const msg = err?.message || 'Failed uploading audio turn.';
          setErrorMsg(msg);
          setDiag((d) => ({ ...d, sttStatus: 'network error', lastError: msg }));
        } finally {
          setProcessing(false);
        }
      };

      mediaRecRef.current = rec;
      rec.start();
      setRecording(true);
      setDiag((d) => ({ ...d, micCaptureStatus: `recording as ${role.toUpperCase()}`, lastError: '-' }));
    } catch (e: any) {
      const msg = e?.name === 'NotAllowedError'
        ? 'Microphone permission denied. Please allow microphone access in your browser address bar.'
        : e?.message || 'Could not access microphone.';
      setErrorMsg(msg);
      setDiag((d) => ({ ...d, micCaptureStatus: 'permission denied / error', lastError: msg }));
    }
  };

  // Text fallback tagged explicitly with active speaker role
  const sendTextTurn = async (e?: React.FormEvent) => {
    e?.preventDefault();
    if (!conf || !textDraft.trim() || processing || conf.status === 'ended') return;
    const text = textDraft.trim();
    setTextDraft('');
    setProcessing(true);
    setErrorMsg('');
    setDiag((d) => ({ ...d, llmStatus: 'mediating...' }));
    try {
      const data = await apiFetch(`/api/conferences/${conf.id}/messages`, {
        method: 'POST',
        body: JSON.stringify({
          speaker_role: activeRole,
          participant_id: activeRole === 'farmer' ? conf.participants.farmer.id : conf.participants.buyer.id,
          speaker_name: activeRole === 'farmer' ? conf.participants.farmer.name : conf.participants.buyer.name,
          transcript: text,
          client_message_id: `${conf.id}-${activeRole}-${Date.now()}`,
          input_source: 'text_fallback',
          language,
          with_tts: audioOutputOn,
        }),
      });
      setConf(data.conference as ConferenceRoomData);
      setDiag((d) => ({
        ...d,
        lastRecognisedSpeaker: `${activeRole.toUpperCase()} (text)`,
        lastTranscript: text,
        llmStatus: data.mediator?.should_respond ? `replied (${data.mediator?.engine})` : `silent mediator (${data.mediator?.engine})`,
        lastError: '-',
      }));
      if (data.ai_message?.transcript) {
        playAiVoice(data.ai_message.transcript, data.tts);
      }
      if (data.mediator?.invalidated_confirmations) {
        pushToast('Terms changed — prior confirmations were reset.', 'info');
      }
    } catch (err: any) {
      setErrorMsg(err.message || 'Could not send message.');
      setDiag((d) => ({ ...d, lastError: err.message || 'Send failed' }));
    } finally {
      setProcessing(false);
    }
  };

  const askAiSummarize = async () => {
    if (!conf) return;
    setProcessing(true);
    try {
      const data = await apiFetch(`/api/conferences/${conf.id}/summarize`, {
        method: 'POST',
        body: JSON.stringify({ language, with_tts: audioOutputOn }),
      });
      setConf(data.conference as ConferenceRoomData);
      if (data.summary) playAiVoice(data.summary, data.tts);
    } catch (e: any) {
      pushToast(e.message || 'Summary failed', 'error');
    } finally {
      setProcessing(false);
    }
  };

  const saveProposedTerms = async () => {
    if (!conf) return;
    try {
      const data = await apiFetch(`/api/conferences/${conf.id}/terms`, {
        method: 'POST',
        body: JSON.stringify({
          price_per_kg: termPrice ? Number(termPrice) : undefined,
          quantity_kg: termQty ? Number(termQty) : undefined,
          transport_deduction: termTransport !== '' ? Number(termTransport) : undefined,
          other_deductions: termOther !== '' ? Number(termOther) : undefined,
          payment_deadline_hours: termPayHours ? Number(termPayHours) : undefined,
          inspection_conditions: termInspection || undefined,
          proposed_by_role: activeRole,
        }),
      });
      setConf(data.conference as ConferenceRoomData);
      setEditingTerms(false);
      pushToast(
        data.invalidated_confirmations
          ? 'Terms updated — prior confirmations were invalidated so both parties must confirm again.'
          : 'Proposed terms updated with deterministic backend math.',
        data.invalidated_confirmations ? 'info' : 'success'
      );
    } catch (e: any) {
      pushToast(e.message || 'Failed updating terms', 'error');
    }
  };

  const confirmParty = async (party: 'farmer' | 'buyer') => {
    if (!conf) return;
    if (conf.conference_mode === 'single_laptop_demo' && activeRole !== party) {
      pushToast(`Switch active role to "Speak as ${party === 'farmer' ? 'Farmer' : 'Buyer'}" first to confirm as ${party}.`, 'error');
      return;
    }
    try {
      const updated: ConferenceRoomData = await apiFetch(`/api/conferences/${conf.id}/confirm`, {
        method: 'POST',
        body: JSON.stringify({
          party,
          speaker_role: activeRole,
          acknowledged_inspection_condition: ackInspection,
        }),
      });
      setConf(updated);
      pushToast(`${party.toUpperCase()} confirmation recorded!`, 'success');
      if (updated.status === 'confirmed' && updated.deal?.deal_token_code) {
        pushToast(`Conditional Deal Token ${updated.deal.deal_token_code} generated!`, 'success');
      }
    } catch (e: any) {
      pushToast(e.message || 'Confirmation failed', 'error');
    }
  };

  const endConference = async () => {
    if (!conf) return;
    if (!window.confirm('End this conference room? The full transcript and any confirmed deal token will be preserved.')) return;
    try {
      const updated = await apiFetch(`/api/conferences/${conf.id}/end`, {
        method: 'POST',
        body: JSON.stringify({ reason: 'Ended from conference interface' }),
      });
      setConf(updated);
      roomRef.current?.disconnect();
      setRtcJoined(false);
      stopAiSpeech();
      pushToast('Conference ended. Transcript preserved.', 'info');
    } catch (e: any) {
      pushToast(e.message || 'Could not end conference', 'error');
    }
  };

  // Accurate AI Orb stage strictly from real system activity
  const aiStage: AgentStage =
    conf?.status === 'confirmed'
      ? 'deal_confirmed'
      : aiSpeaking
      ? 'speaking'
      : processing
      ? 'processing'
      : recording
      ? 'listening'
      : rtcJoined
      ? 'conference_active'
      : 'idle';

  const isDemoMode = conf?.conference_mode === 'single_laptop_demo';
  const isFpoConf = conf?.seller_type === 'FPO';
  const sellerLabel = isFpoConf ? 'FPO Representative' : 'Farmer';
  const sellerShort = isFpoConf ? 'FPO' : 'Farmer';
  const terms = conf?.proposed_terms || {};
  const agreed = conf?.agreed_terms || {};

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-white text-sm font-extrabold text-[#76B947]">
        Loading 3-Way Conference Room...
      </div>
    );
  }

  if (!conf) {
    return (
      <div className="flex min-h-screen flex-col items-center justify-center gap-4 bg-white p-6 text-center text-[#283B2A]">
        <AlertTriangle className="h-10 w-10 text-[#E88B59]" />
        <h1 className="font-display text-xl font-bold">Conference Room Unavailable</h1>
        <p className="max-w-md text-sm font-semibold text-[#5F705D]">{errorMsg || 'Room not found.'}</p>
        <Link to="/live">
          <Button>
            <ArrowLeft className="h-4 w-4" /> Back to Live Auctions
          </Button>
        </Link>
      </div>
    );
  }

  const farmerRemoteJoined = Boolean(conf.participants.farmer.joined_at) || rtcParticipants.some((p) => p.identity.startsWith('farmer-'));
  const buyerRemoteJoined = Boolean(conf.participants.buyer.joined_at) || rtcParticipants.some((p) => p.identity.startsWith('buyer-'));
  const farmerSpeaking = recording && activeRole === 'farmer';
  const buyerSpeaking = recording && activeRole === 'buyer';

  return (
    <div className="min-h-screen bg-[#FFF9EC] text-[#283B2A]">
      <div ref={remoteAudioBoxRef} className="hidden" />
      <audio ref={ttsAudioRef} playsInline preload="auto" className="hidden" />

      {/* Bright Friendly Top Bar */}
      <header className="sticky top-0 z-30 border-b-2 border-[#D4E3C3] bg-white">
        <div className="mx-auto flex max-w-[1440px] flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-6">
          <div className="flex items-center gap-3">
            <Link
              to={user?.role === 'buyer' ? '/buyer' : user?.role === 'farmer' ? '/farmer' : '/live'}
              className="rounded-xl border-2 border-[#D4E3C3] bg-white p-2 text-[#283B2A] hover:bg-[#FFF9EC]"
              title="Back to dashboard"
            >
              <ArrowLeft className="h-4 w-4" />
            </Link>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-display text-lg font-bold tracking-tight text-[#283B2A]">Rythu<span className="text-[#E88B59]">Saarathi</span></span>
                <span className="rounded-xl border-2 border-[#D4E3C3] bg-[#FFF9EC] px-2 py-0.5 font-mono text-xs font-extrabold text-[#283B2A]">
                  {conf.conference_code}
                </span>
                <StatusBadge status={conf.status} />
                <span className="inline-flex items-center gap-1 text-xs font-extrabold text-[#5F705D] tabular-nums">
                  <Clock className="h-3.5 w-3.5" /> {formatDuration(elapsedSec)}
                </span>
                <span className={`inline-flex items-center gap-1 rounded-full border-2 px-2.5 py-0.5 text-[10px] font-extrabold ${wsConnected ? 'border-[#76B947] bg-[#E8F2DC] text-[#367C39]' : 'border-[#F4C95D] bg-[#FFF6DC] text-[#8A6510]'}`}>
                  <span className={`h-1.5 w-1.5 rounded-full ${wsConnected ? 'bg-[#76B947]' : 'bg-[#E88B59]'}`} />
                  {wsConnected ? 'Sync Live' : 'Reconnecting'}
                </span>
              </div>
              {conf.auction_code && (
                <p className="text-[11px] font-bold text-[#5F705D]">
                  Auction {conf.auction_code} {conf.call_request_code ? `• Request ${conf.call_request_code}` : ''}
                </p>
              )}
            </div>
          </div>

          {/* Mode Selector (clearly separating Real vs Single Laptop Demo) */}
          <div className="flex flex-wrap items-center gap-2">
            <div className="inline-flex rounded-2xl border-2 border-[#D4E3C3] bg-[#FFF9EC] p-1">
              <button
                type="button"
                onClick={() => handleModeSwitch('single_laptop_demo')}
                className={`inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-extrabold transition ${
                  isDemoMode ? 'border-b-[3px] border-[#C46838] bg-[#E88B59] text-white' : 'text-[#5F705D] hover:text-[#283B2A]'
                }`}
              >
                <Laptop className="h-3.5 w-3.5" /> Single Laptop Demo Mode
              </button>
              <button
                type="button"
                onClick={() => handleModeSwitch('real')}
                className={`inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-extrabold transition ${
                  !isDemoMode ? 'border-b-[3px] border-[#5A9532] bg-[#76B947] text-white' : 'text-[#5F705D] hover:text-[#283B2A]'
                }`}
              >
                <Radio className="h-3.5 w-3.5" /> Real Multi-Participant
              </button>
            </div>
            <select
              value={language}
              onChange={(e) => setLanguage(e.target.value as 'te' | 'en')}
              aria-label="Language"
              className="rounded-xl border-2 border-[#D4E3C3] bg-white px-2.5 py-1.5 text-xs font-extrabold text-[#283B2A]"
            >
              <option value="te">తెలుగు (Telugu)</option>
              <option value="en">English</option>
            </select>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-[1440px] space-y-5 px-4 py-5 text-[#283B2A] sm:px-6">
        {/* Honest Mode Banner */}
        {isDemoMode ? (
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border-2 border-[#F4C95D] bg-[#FFF6DC] px-4 py-2.5 text-xs font-bold text-[#6E500A]">
            <span className="flex items-center gap-2">
              <Laptop className="h-4 w-4 shrink-0 text-[#E88B59]" />
              <span><strong>Single Laptop Demo Mode</strong> — One presenter operates both {sellerShort} &amp; Buyer roles with one microphone using real STT, real AI mediation, real DB persistence, and separate confirmations. This does NOT transmit audio across separate devices.</span>
            </span>
          </div>
        ) : (
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border-2 border-[#76B947] bg-[#E8F2DC] px-4 py-2.5 text-xs font-bold text-[#367C39]">
            <span className="flex items-center gap-2">
              <Radio className="h-4 w-4 shrink-0 text-[#76B947]" />
              <span><strong>Real Multi-Participant WebRTC Room</strong> ({conf.livekit_room}) — Share this URL across separate tabs/devices. Connection indicators reflect actual LiveKit participants only.</span>
            </span>
          </div>
        )}

        {errorMsg && (
          <div className="flex items-start justify-between gap-3 rounded-2xl border-2 border-[#D9534F] bg-[#FDECEC] px-4 py-3 text-xs font-bold text-[#8C2623]">
            <span className="flex items-start gap-2">
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" /> {errorMsg}
            </span>
            <button onClick={() => setErrorMsg('')} className="font-extrabold underline">Dismiss</button>
          </div>
        )}

        {/* 3 Participant Cards Row */}
        <section className="grid gap-4 md:grid-cols-3">
          {/* Farmer / FPO Representative Card */}
          <Card className={`relative transition ${farmerSpeaking ? 'border-[#76B947] ring-4 ring-[#E8F2DC]' : 'border-[#D4E3C3]'}`}>
            <div className="flex items-start justify-between gap-2">
              <div>
                <span className={`inline-flex items-center gap-1 rounded-full border-2 px-2.5 py-0.5 text-[10px] font-extrabold uppercase ${isFpoConf ? 'border-[#E88B59] bg-[#FDEEE5] text-[#8A3EC4]' : 'border-[#76B947] bg-[#E8F2DC] text-[#367C39]'}`}>
                  {isFpoConf ? `FPO Representative (${conf.contributing_farmers_count || 1} farmers)` : 'Farmer'}
                </span>
                <h2 className="mt-2 font-display text-xl font-bold text-[#283B2A]">{conf.participants.farmer.name}</h2>
                <p className="text-xs font-semibold text-[#5F705D]">{conf.participants.farmer.location}</p>
              </div>
              <span className={`rounded-full px-2.5 py-1 text-[10px] font-extrabold ${
                isDemoMode
                  ? activeRole === 'farmer' ? 'bg-[#76B947] text-white' : 'bg-[#FFF9EC] text-[#5F705D]'
                  : farmerRemoteJoined ? 'bg-[#76B947] text-white' : 'bg-[#FFF9EC] text-[#5F705D]'
              }`}>
                {isDemoMode ? (activeRole === 'farmer' ? 'Local Role Active' : 'Local Demo Role') : farmerRemoteJoined ? 'Connected' : 'Not Joined'}
              </span>
            </div>
            <div className="mt-4 flex items-center justify-between text-xs">
              <span className="flex items-center gap-1.5 font-extrabold text-[#5F705D]">
                {farmerSpeaking ? <Mic className="h-3.5 w-3.5 animate-pulse text-[#76B947]" /> : <MicOff className="h-3.5 w-3.5 text-[#93A68D]" />}
                {farmerSpeaking ? 'Speaking now' : 'Idle / Listening'}
              </span>
              {conf.farmer_confirmed_at && (
                <span className="inline-flex items-center gap-1 font-extrabold text-[#367C39]">
                  <CheckCircle2 className="h-3.5 w-3.5 text-[#76B947]" /> Confirmed
                </span>
              )}
            </div>
            {farmerSpeaking && <div className="mt-3"><AudioWaveformBars level={audioLevel} active barCount={16} /></div>}
          </Card>

          {/* AI Broker Center Card — Animated RythuBot AI Broker wearing headset */}
          <Card className="flex flex-col items-center justify-center border-2 border-[#367C39] bg-white text-center text-[#283B2A]">
            <span className="mb-2 inline-flex items-center gap-1 rounded-full border-2 border-[#76B947] bg-[#E8F2DC] px-3 py-0.5 text-[10px] font-extrabold uppercase tracking-wider text-[#367C39]">
              <Sparkles className="h-3 w-3" /> RythuSaarathi AI Broker
            </span>
            <VoiceOrb stage={aiStage} audioLevel={aiSpeaking ? 0.65 : recording ? audioLevel : 0} size="md" accent="broker" />
            <p className="mt-2 text-xs font-extrabold text-[#283B2A]">
              {aiSpeaking
                ? 'Speaking aloud (mic paused)'
                : processing
                ? 'Analyzing & mediating...'
                : recording
                ? `Listening to ${activeRole === 'farmer' ? sellerLabel : 'Buyer'}...`
                : 'Ready — mediating silently'}
            </p>
            <p className="mt-0.5 text-[10px] font-bold text-[#5F705D]">Engine: {conf.participants.ai_broker.engine}</p>
          </Card>

          {/* Buyer Card */}
          <Card className={`relative transition ${buyerSpeaking ? 'border-[#69C9E8] ring-4 ring-[#E6F6FC]' : 'border-[#D4E3C3]'}`}>
            <div className="flex items-start justify-between gap-2">
              <div>
                <span className="inline-flex items-center gap-1 rounded-full border-2 border-[#69C9E8] bg-[#E6F6FC] px-2.5 py-0.5 text-[10px] font-extrabold uppercase text-[#3FA3C6]">
                  Buyer
                </span>
                <h2 className="mt-2 font-display text-xl font-bold text-[#283B2A]">{conf.participants.buyer.name}</h2>
                <p className="text-xs font-semibold text-[#5F705D]">
                  {conf.participants.buyer.location} • Reliability {conf.participants.buyer.reliability_score}/100
                </p>
              </div>
              <span className={`rounded-full px-2.5 py-1 text-[10px] font-extrabold ${
                isDemoMode
                  ? activeRole === 'buyer' ? 'bg-[#69C9E8] text-[#15251F]' : 'bg-[#FFF9EC] text-[#5F705D]'
                  : buyerRemoteJoined ? 'bg-[#69C9E8] text-[#15251F]' : 'bg-[#FFF9EC] text-[#5F705D]'
              }`}>
                {isDemoMode ? (activeRole === 'buyer' ? 'Local Role Active' : 'Local Demo Role') : buyerRemoteJoined ? 'Connected' : 'Not Joined'}
              </span>
            </div>
            <div className="mt-4 flex items-center justify-between text-xs">
              <span className="flex items-center gap-1.5 font-extrabold text-[#5F705D]">
                {buyerSpeaking ? <Mic className="h-3.5 w-3.5 animate-pulse text-[#69C9E8]" /> : <MicOff className="h-3.5 w-3.5 text-[#93A68D]" />}
                {buyerSpeaking ? 'Speaking now' : 'Idle / Listening'}
              </span>
              {conf.buyer_confirmed_at && (
                <span className="inline-flex items-center gap-1 font-extrabold text-[#3FA3C6]">
                  <CheckCircle2 className="h-3.5 w-3.5 text-[#69C9E8]" /> Confirmed
                </span>
              )}
            </div>
            {buyerSpeaking && <div className="mt-3"><AudioWaveformBars level={audioLevel} active barCount={16} /></div>}
          </Card>
        </section>

        {/* Single Laptop Demo Role-Tagged Mic Controls */}
        {isDemoMode && conf.status !== 'ended' && (
          <Card className="border-2 border-[#F4C95D] bg-white">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex flex-wrap items-center gap-3">
                <button
                  type="button"
                  disabled={processing}
                  onClick={() => {
                    if (recording && activeRole === 'farmer') stopRecordingAndSend();
                    else {
                      if (recording) stopRecordingAndSend();
                      startRecordingForRole('farmer');
                    }
                  }}
                  className={`inline-flex items-center gap-2 rounded-2xl border-b-[4px] border-[#5A9532] bg-[#76B947] px-6 py-3.5 text-sm font-extrabold uppercase tracking-wide text-white transition active:translate-y-[2px] active:border-b-[2px] disabled:opacity-50 ${
                    recording && activeRole === 'farmer' ? 'ring-4 ring-[#E8F2DC]' : 'hover:brightness-105'
                  }`}
                >
                  <Mic className={`h-4 w-4 ${recording && activeRole === 'farmer' ? 'animate-pulse' : ''}`} />
                  {recording && activeRole === 'farmer' ? `Stop & Send (${sellerShort})` : `Speak as ${sellerShort}`}
                </button>

                <button
                  type="button"
                  disabled={processing}
                  onClick={() => {
                    if (recording && activeRole === 'buyer') stopRecordingAndSend();
                    else {
                      if (recording) stopRecordingAndSend();
                      startRecordingForRole('buyer');
                    }
                  }}
                  className={`inline-flex items-center gap-2 rounded-2xl border-b-[4px] border-[#3FA3C6] bg-[#69C9E8] px-6 py-3.5 text-sm font-extrabold uppercase tracking-wide text-[#15251F] transition active:translate-y-[2px] active:border-b-[2px] disabled:opacity-50 ${
                    recording && activeRole === 'buyer' ? 'ring-4 ring-[#E6F6FC]' : 'hover:brightness-105'
                  }`}
                >
                  <Mic className={`h-4 w-4 ${recording && activeRole === 'buyer' ? 'animate-pulse' : ''}`} />
                  {recording && activeRole === 'buyer' ? 'Stop & Send (Buyer)' : 'Speak as Buyer'}
                </button>
              </div>

              <div className="flex items-center gap-2 text-xs font-extrabold">
                <span className="text-[#5F705D]">Active Role:</span>
                <button
                  type="button"
                  onClick={() => setActiveRole('farmer')}
                  className={`rounded-xl border-2 px-3 py-1 font-extrabold transition ${activeRole === 'farmer' ? 'border-[#76B947] bg-[#E8F2DC] text-[#367C39]' : 'border-transparent text-[#93A68D] hover:text-[#283B2A]'}`}
                >
                  {sellerShort}
                </button>
                <button
                  type="button"
                  onClick={() => setActiveRole('buyer')}
                  className={`rounded-xl border-2 px-3 py-1 font-extrabold transition ${activeRole === 'buyer' ? 'border-[#69C9E8] bg-[#E6F6FC] text-[#3FA3C6]' : 'border-transparent text-[#93A68D] hover:text-[#283B2A]'}`}
                >
                  Buyer
                </button>
              </div>
            </div>
          </Card>
        )}

        {/* Real Mode WebRTC Controls */}
        {!isDemoMode && conf.status !== 'ended' && (
          <Card className="flex flex-wrap items-center justify-between gap-3 border-2 border-[#76B947] bg-white">
            <div className="flex flex-wrap items-center gap-2 text-xs font-extrabold text-[#283B2A]">
              <Users className="h-4 w-4 text-[#76B947]" />
              <span>LiveKit Connected: <strong>{rtcParticipants.length}</strong></span>
              <span className="text-[#93A68D]">|</span>
              <span>Remote Audio Tracks: <strong>{remoteAudioTracks}</strong></span>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              {!rtcJoined ? (
                <Button onClick={joinRealRoom}>
                  <Mic className="h-4 w-4" /> Join Real Shared Audio Room
                </Button>
              ) : (
                <>
                  <Button variant={rtcMuted ? 'amber' : 'outline'} onClick={toggleRtcMute}>
                    {rtcMuted ? <MicOff className="h-4 w-4" /> : <Mic className="h-4 w-4" />}
                    {rtcMuted ? 'Unmute Mic' : 'Mute Mic'}
                  </Button>
                  <Button
                    variant="secondary"
                    disabled={processing}
                    onClick={() => (recording ? stopRecordingAndSend() : startRecordingForRole(user?.role === 'buyer' ? 'buyer' : activeRole))}
                  >
                    <Sparkles className="h-4 w-4" />
                    {recording ? 'Stop & Save Audio Proof' : 'Record Turn & Save Proof'}
                  </Button>
                </>
              )}
            </div>
          </Card>
        )}

        {/* Main Split: Shared Live Transcript + Shared Negotiation Panel */}
        <div className="grid gap-5 lg:grid-cols-12">
          {/* Shared Live Transcript */}
          <Card className="flex h-[540px] flex-col p-0 lg:col-span-7">
            <div className="flex items-center justify-between border-b-2 border-[#D4E3C3] px-5 py-3">
              <div>
                <h2 className="font-display text-base font-bold text-[#283B2A]">Shared Live Transcript</h2>
                <p className="text-[11px] font-semibold text-[#5F705D]">
                  Green: {sellerShort} • Sky Blue: Buyer • Terracotta: RythuSaarathi AI Broker — persisted in DB across refreshes.
                </p>
              </div>
              <span className="rounded-full border-2 border-[#D4E3C3] bg-[#FFF9EC] px-2.5 py-0.5 text-[10px] font-extrabold text-[#283B2A]">
                {conf.messages.length} msgs
              </span>
            </div>

            <div className="flex-1 space-y-3 overflow-y-auto px-5 py-4">
              {conf.messages.map((m) => {
                const style =
                  m.speaker_role === 'farmer'
                    ? 'border-[#76B947] bg-[#E8F2DC] text-[#275D29]'
                    : m.speaker_role === 'buyer'
                    ? 'border-[#69C9E8] bg-[#E6F6FC] text-[#1F5F75]'
                    : m.speaker_role === 'ai_broker'
                    ? 'border-[#E88B59] bg-[#FDEEE5] text-[#8E431E]'
                    : 'border-[#D4E3C3] bg-[#FFF9EC] text-[#283B2A]';
                const badge =
                  m.speaker_role === 'farmer'
                    ? 'bg-[#76B947] text-white'
                    : m.speaker_role === 'buyer'
                    ? 'bg-[#69C9E8] text-[#15251F]'
                    : m.speaker_role === 'ai_broker'
                    ? 'bg-[#E88B59] text-white'
                    : 'bg-[#5F705D] text-white';
                return (
                  <div key={m.id} className={`rounded-2xl border-2 p-3.5 ${style}`}>
                    <div className="mb-1 flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <span className={`rounded-full px-2 py-0.5 text-[10px] font-extrabold uppercase ${badge}`}>
                          {m.speaker_role === 'farmer' ? sellerShort : m.speaker_role.replace('_', ' ')}
                        </span>
                        <span className="text-xs font-extrabold">{m.speaker_name}</span>
                        {m.input_source === 'text_fallback' && (
                          <span className="text-[9px] font-extrabold uppercase opacity-60">typed</span>
                        )}
                      </div>
                      <span className="text-[10px] font-bold opacity-60 tabular-nums">
                        {m.created_at ? new Date(m.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' }) : ''}
                      </span>
                    </div>
                    <p className="text-sm font-semibold leading-relaxed telugu-text">{m.transcript}</p>
                    {m.metadata?.audio_url && (
                      <div className="mt-2 flex flex-wrap items-center gap-2">
                        <audio controls preload="none" src={`${API_BASE}${m.metadata.audio_url}`} className="h-8 max-w-full flex-1" />
                        <a
                          href={`${API_BASE}${m.metadata.audio_url}`}
                          download={`${conf.conference_code}-${m.speaker_role}.webm`}
                          className="inline-flex items-center gap-1 rounded-xl border-2 border-current/20 bg-white/80 px-2.5 py-1 text-[10px] font-extrabold hover:bg-white"
                        >
                          <Download className="h-3 w-3" /> Save Audio
                        </a>
                      </div>
                    )}
                  </div>
                );
              })}
              <div ref={transcriptEndRef} />
            </div>

            {conf.status !== 'ended' && (
              <form onSubmit={sendTextTurn} className="flex items-center gap-2 border-t-2 border-[#D4E3C3] p-3">
                <span className={`shrink-0 rounded-xl px-2.5 py-1 text-[10px] font-extrabold uppercase text-white ${activeRole === 'farmer' ? 'bg-[#76B947]' : 'bg-[#69C9E8]'}`}>
                  {activeRole === 'farmer' ? sellerShort : 'Buyer'}
                </span>
                <input
                  value={textDraft}
                  onChange={(e) => setTextDraft(e.target.value)}
                  placeholder={`Fallback text as ${activeRole === 'farmer' ? sellerLabel : 'Buyer'} (e.g., ₹168 ఇవ్వగలరా?)...`}
                  className="flex-1 rounded-2xl border-2 border-[#D4E3C3] bg-[#FFF9EC] px-3.5 py-2 text-sm font-semibold outline-none focus:border-[#69C9E8] focus:bg-white"
                />
                <Button type="submit" size="sm" disabled={!textDraft.trim() || processing}>
                  <Send className="h-3.5 w-3.5" /> Send
                </Button>
              </form>
            )}
          </Card>

          {/* Shared Negotiation Panel */}
          <div className="space-y-4 lg:col-span-5">
            <Card>
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-extrabold">Shared Negotiation Terms</h2>
                {conf.status !== 'ended' && (
                  <button
                    type="button"
                    onClick={() => {
                      setTermPrice(String(terms.latest_price_per_kg ?? ''));
                      setTermQty(String(terms.quantity_kg ?? ''));
                      setTermTransport(String(terms.transport_deduction ?? 0));
                      setTermOther(String(terms.other_deductions ?? 0));
                      setTermPayHours(String(terms.payment_deadline_hours ?? 48));
                      setTermInspection(String(terms.inspection_conditions ?? ''));
                      setEditingTerms((v) => !v);
                    }}
                    className="inline-flex items-center gap-1 text-xs font-bold text-forest hover:underline"
                  >
                    <Edit3 className="h-3.5 w-3.5" /> {editingTerms ? 'Cancel' : 'Propose Terms'}
                  </button>
                )}
              </div>

              <div className="mt-3 rounded-2xl border-2 border-[#E8F2DC] bg-[#E8F2DC]/60 p-3 text-xs">
                <p className="font-extrabold text-[#367C39]">{terms.crop_name} — {terms.variety_name}</p>
                <p className="font-semibold text-[#283B2A]">
                  {terms.location} • Quality: {terms.declared_quality || 'Farmer declared'} (not lab-certified)
                </p>
              </div>

              {editingTerms ? (
                <div className="mt-3 space-y-2.5 text-xs">
                  <div className="grid grid-cols-2 gap-2">
                    <label className="block">
                      <span className="font-semibold text-slate-600">Proposed Price (₹/kg)</span>
                      <input type="number" step="0.5" value={termPrice} onChange={(e) => setTermPrice(e.target.value)} className="mt-1 w-full rounded-lg border px-2.5 py-1.5" />
                    </label>
                    <label className="block">
                      <span className="font-semibold text-slate-600">Quantity (kg)</span>
                      <input type="number" value={termQty} onChange={(e) => setTermQty(e.target.value)} className="mt-1 w-full rounded-lg border px-2.5 py-1.5" />
                    </label>
                    <label className="block">
                      <span className="font-semibold text-slate-600">Transport Deduction (₹)</span>
                      <input type="number" value={termTransport} onChange={(e) => setTermTransport(e.target.value)} className="mt-1 w-full rounded-lg border px-2.5 py-1.5" />
                    </label>
                    <label className="block">
                      <span className="font-semibold text-slate-600">Other Deductions (₹)</span>
                      <input type="number" value={termOther} onChange={(e) => setTermOther(e.target.value)} className="mt-1 w-full rounded-lg border px-2.5 py-1.5" />
                    </label>
                    <label className="block col-span-2">
                      <span className="font-semibold text-slate-600">Payment Timeline (hours)</span>
                      <input type="number" value={termPayHours} onChange={(e) => setTermPayHours(e.target.value)} className="mt-1 w-full rounded-lg border px-2.5 py-1.5" />
                    </label>
                    <label className="block col-span-2">
                      <span className="font-semibold text-slate-600">Inspection Conditions</span>
                      <input value={termInspection} onChange={(e) => setTermInspection(e.target.value)} className="mt-1 w-full rounded-lg border px-2.5 py-1.5" />
                    </label>
                  </div>
                  <p className="text-[11px] text-amber-700">
                    Changing terms resets any prior single-party confirmation so both parties re-confirm.
                  </p>
                  <Button size="sm" className="w-full" onClick={saveProposedTerms}>
                    Save Proposed Terms (Recalculate Net)
                  </Button>
                </div>
              ) : (
                <dl className="mt-3 space-y-1.5 text-xs">
                  <div className="flex justify-between"><dt className="text-slate-500">Quantity</dt><dd className="font-bold tabular-nums">{formatKg(terms.quantity_kg || 0)}</dd></div>
                  <div className="flex justify-between"><dt className="text-slate-500">Original {sellerShort} Expected</dt><dd className="tabular-nums">{terms.original_expected_price_per_kg ? `₹${terms.original_expected_price_per_kg}/kg` : 'Not specified'}</dd></div>
                  <div className="flex justify-between"><dt className="text-slate-500">Original Buyer Bid</dt><dd className="tabular-nums">{terms.original_bid_price_per_kg ? `₹${terms.original_bid_price_per_kg}/kg` : 'None yet'}</dd></div>
                  <div className="flex justify-between"><dt className="text-slate-500">Latest Proposed Price</dt><dd className="font-extrabold text-amber-700 tabular-nums">₹{Number(terms.latest_price_per_kg || 0).toFixed(2)}/kg</dd></div>
                  <div className="flex justify-between"><dt className="text-slate-500">Mutually Confirmed Price</dt><dd className="font-extrabold text-emerald-700 tabular-nums">{agreed.mutually_confirmed_price_per_kg ? `₹${Number(agreed.mutually_confirmed_price_per_kg).toFixed(2)}/kg` : 'Pending both confirmations'}</dd></div>
                  <div className="flex justify-between border-t border-sage-light/60 pt-1.5"><dt className="text-slate-500">Gross Amount</dt><dd className="tabular-nums">{formatINR(terms.gross_amount || 0)}</dd></div>
                  <div className="flex justify-between"><dt className="text-slate-500">Transport ({terms.transport_responsibility || 'buyer'})</dt><dd className="text-red-600 tabular-nums">− {formatINR(terms.transport_deduction || 0)}</dd></div>
                  <div className="flex justify-between"><dt className="text-slate-500">Other Deductions</dt><dd className="text-red-600 tabular-nums">− {formatINR(terms.other_deductions || 0)}</dd></div>
                  <div className="flex justify-between border-t-2 border-[#D4E3C3] pt-2 text-base font-extrabold text-[#367C39]">
                    <dt>Expected Net Earnings</dt>
                    <dd className="tabular-nums">{formatINR(terms.net_amount || 0)}</dd>
                  </div>
                  <div className="flex justify-between pt-1"><dt className="text-slate-500">Payment</dt><dd className="font-semibold">{terms.payment_method} ({terms.payment_deadline_hours || 48}h)</dd></div>
                  <div className="flex justify-between"><dt className="text-slate-500">Inspection</dt><dd className="max-w-[200px] text-right font-medium">{terms.inspection_conditions}</dd></div>
                </dl>
              )}

              {/* Mutual Confirmation */}
              <div className="mt-4 space-y-2.5 border-t border-sage-light/70 pt-3 dark:border-emerald-900">
                <label className="flex items-start gap-2 text-[11px] text-slate-600 dark:text-slate-300">
                  <input type="checkbox" checked={ackInspection} onChange={(e) => setAckInspection(e.target.checked)} className="mt-0.5 accent-forest" />
                  <span>Both parties acknowledge this deal is conditional upon physical quality inspection — NOT proof of payment or delivery.</span>
                </label>

                <div className="grid grid-cols-2 gap-2">
                  <Button
                    size="sm"
                    variant={conf.farmer_confirmed_at ? 'secondary' : 'primary'}
                    disabled={Boolean(conf.farmer_confirmed_at) || !ackInspection || conf.status === 'ended'}
                    onClick={() => confirmParty('farmer')}
                  >
                    <CheckCircle2 className="h-3.5 w-3.5" />
                    {conf.farmer_confirmed_at ? `${sellerShort} Confirmed` : `Confirm ${sellerShort}`}
                  </Button>
                  <Button
                    size="sm"
                    variant={conf.buyer_confirmed_at ? 'secondary' : 'amber'}
                    disabled={Boolean(conf.buyer_confirmed_at) || !ackInspection || conf.status === 'ended'}
                    onClick={() => confirmParty('buyer')}
                  >
                    <CheckCircle2 className="h-3.5 w-3.5" />
                    {conf.buyer_confirmed_at ? 'Buyer Confirmed' : 'Confirm Buyer'}
                  </Button>
                </div>

                {isFpoConf && (conf.member_allocations || []).length > 0 && (
                  <div className="rounded-xl border border-emerald-200 bg-emerald-50/50 p-3 text-[11px] dark:border-emerald-900 dark:bg-emerald-950/20">
                    <p className="mb-1.5 font-extrabold text-forest dark:text-emerald-300">
                      Member-Wise Payout Preview ({conf.member_allocations!.length} farmers)
                    </p>
                    <div className="space-y-1">
                      {conf.member_allocations!.map((al) => (
                        <div key={al.member_id} className="flex items-center justify-between gap-2 border-b border-emerald-200/60 pb-1 last:border-0 last:pb-0">
                          <span className="truncate font-semibold">{al.farmer_name} ({formatKg(al.contributed_qty_kg)} • {al.share_pct}%)</span>
                          <span className="shrink-0 font-bold tabular-nums text-forest">
                            {formatINR(al.gross_amount)} <span className="font-normal text-slate-500">(net {formatINR(al.net_amount)})</span>
                          </span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {conf.deal?.deal_token_code && (
                  <RythuBotCelebration
                    variant="broker"
                    title={`Deal Token Ready — ${conf.deal.deal_token_code}`}
                    subtitle={`Status: ${conf.deal.status} • Agreed ${formatINR(conf.deal.net_amount)} net. Physical inspection pending.`}
                  >
                    <Button
                      size="sm"
                      variant="outline"
                      className="w-full"
                      onClick={() => downloadPdfWithAuth(`/api/deals/${conf.deal!.id}/token.pdf`, `${conf.deal!.deal_token_code}.pdf`)}
                    >
                      <Download className="h-3.5 w-3.5" /> Download Conditional Deal Token PDF
                    </Button>
                  </RythuBotCelebration>
                )}
              </div>
            </Card>
          </div>
        </div>

        {/* Recorded Audio Proof (Call Evidence) — prominently shown for replay & download */}
        {(() => {
          const audioClips = conf.messages.filter((m) => m.metadata?.audio_url);
          return (
            <Card className={conf.status === 'confirmed' || conf.status === 'ended' ? 'border-emerald-300 bg-emerald-50/40 dark:border-emerald-800 dark:bg-emerald-950/20' : ''}>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h2 className="inline-flex items-center gap-2 text-sm font-extrabold">
                    <ShieldCheck className="h-4 w-4 text-forest dark:text-emerald-400" />
                    Recorded Audio Proof (Call Evidence)
                  </h2>
                  <p className="text-[11px] text-slate-500">
                    Saved voice recordings from Farmer &amp; Buyer turns — replay or download as transaction proof.
                  </p>
                </div>
                <span className="rounded-full bg-forest/10 px-2.5 py-0.5 text-[10px] font-bold text-forest dark:bg-emerald-950 dark:text-emerald-300">
                  {audioClips.length} recording{audioClips.length === 1 ? '' : 's'} saved
                </span>
              </div>
              {audioClips.length === 0 ? (
                <p className="mt-3 rounded-xl bg-canvas p-3 text-xs text-slate-500 dark:bg-[#0b1411]">
                  No audio recordings saved yet. Tap <strong>Record Turn &amp; Save Proof</strong> (or <strong>Speak as Farmer / Buyer</strong>) to save playable audio evidence here.
                </p>
              ) : (
                <div className="mt-3 space-y-2.5">
                  {audioClips.map((m, idx) => (
                    <div
                      key={m.id}
                      className="flex flex-col gap-2 rounded-xl border border-sage-light/70 bg-white p-3 text-xs sm:flex-row sm:items-center sm:justify-between dark:border-emerald-900 dark:bg-[#0e1714]"
                    >
                      <div className="min-w-0 flex-1">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="font-mono text-[10px] font-bold text-slate-400">#{idx + 1}</span>
                          <span className={`rounded-full px-2 py-0.5 text-[10px] font-bold uppercase text-white ${m.speaker_role === 'farmer' ? 'bg-emerald-600' : 'bg-blue-600'}`}>
                            {m.speaker_role}
                          </span>
                          <span className="font-bold">{m.speaker_name}</span>
                          <span className="text-[10px] text-slate-500 tabular-nums">
                            {m.created_at ? new Date(m.created_at).toLocaleString() : ''}
                          </span>
                        </div>
                        <p className="mt-1 text-xs text-slate-600 telugu-text dark:text-slate-300">{m.transcript}</p>
                      </div>
                      <div className="flex flex-wrap items-center gap-2">
                        <audio controls preload="none" src={`${API_BASE}${m.metadata!.audio_url}`} className="h-9 max-w-[260px]" />
                        <a
                          href={`${API_BASE}${m.metadata!.audio_url}`}
                          download={`${conf.conference_code}-${idx + 1}-${m.speaker_role}.webm`}
                          className="inline-flex items-center gap-1 rounded-lg border border-sage-light px-2.5 py-1.5 text-[11px] font-bold text-forest hover:bg-forest-soft dark:border-emerald-800 dark:text-emerald-300"
                        >
                          <Download className="h-3.5 w-3.5" /> Download
                        </a>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </Card>
          );
        })()}

        {/* Bottom Action Bar */}
        <Card className="flex flex-wrap items-center justify-between gap-3 py-3">
          <div className="flex flex-wrap items-center gap-2">
            <Button variant="outline" size="sm" onClick={() => { if (audioOutputOn) stopAiSpeech(); setAudioOutputOn((v) => !v); }}>
              {audioOutputOn ? <Volume2 className="h-4 w-4" /> : <VolumeX className="h-4 w-4" />}
              {audioOutputOn ? 'AI Audio On' : 'AI Audio Muted'}
            </Button>
            <Button variant="secondary" size="sm" disabled={processing || conf.status === 'ended'} onClick={askAiSummarize}>
              <Sparkles className="h-4 w-4" /> Ask AI to Summarise
            </Button>
            <Button variant="outline" size="sm" disabled={processing || conf.status === 'ended'} onClick={askAiSummarize}>
              <CheckCircle2 className="h-4 w-4" /> Request Deal Confirmation
            </Button>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Button variant="outline" size="sm" onClick={leaveCallKeepConference}>
              <LogOut className="h-4 w-4" /> Leave Call
            </Button>
            {conf.status !== 'ended' && (
              <Button variant="danger" size="sm" onClick={endConference}>
                <PhoneOff className="h-4 w-4" /> End Conference
              </Button>
            )}
          </div>
        </Card>

        {/* Expandable Real-Time Audio Diagnostics Panel */}
        <Card className="p-0 overflow-hidden">
          <button
            type="button"
            onClick={() => setDiagOpen((v) => !v)}
            className="flex w-full items-center justify-between px-5 py-3 text-left text-xs font-extrabold hover:bg-canvas dark:hover:bg-emerald-950/30"
          >
            <span className="inline-flex items-center gap-2">
              <Activity className="h-4 w-4 text-forest" />
              Real-Time Audio Diagnostics ({isDemoMode ? 'Single Laptop Demo Mode' : 'Real Multi-Participant Mode'})
            </span>
            {diagOpen ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
          </button>
          {diagOpen && (
            <div className="grid gap-3 border-t border-sage-light/70 bg-canvas p-4 text-xs sm:grid-cols-2 lg:grid-cols-4 dark:border-emerald-900 dark:bg-[#0b1411]">
              <div><span className="text-slate-500 block">Conference ID</span><strong className="font-mono">{conf.conference_code}</strong></div>
              <div><span className="text-slate-500 block">Backend WS Sync</span><strong>{wsConnected ? 'Connected' : 'Disconnected'}</strong></div>
              {isDemoMode ? (
                <>
                  <div><span className="text-slate-500 block">Selected Human Role</span><strong>{activeRole.toUpperCase()}</strong></div>
                  <div><span className="text-slate-500 block">Mic Capture Status</span><strong>{diag.micCaptureStatus}</strong></div>
                  <div><span className="text-slate-500 block">STT Status</span><strong>{diag.sttStatus}</strong></div>
                  <div><span className="text-slate-500 block">Last Recognised Speaker</span><strong>{diag.lastRecognisedSpeaker}</strong></div>
                  <div><span className="text-slate-500 block">LLM Mediator Status</span><strong>{diag.llmStatus}</strong></div>
                  <div><span className="text-slate-500 block">TTS Playback Status</span><strong>{diag.ttsStatus}</strong></div>
                </>
              ) : (
                <>
                  <div><span className="text-slate-500 block">LiveKit Room</span><strong className="font-mono">{conf.livekit_room}</strong></div>
                  <div><span className="text-slate-500 block">Connected Participants</span><strong>{rtcParticipants.length}</strong></div>
                  <div><span className="text-slate-500 block">Local Mic Track</span><strong>{localMicTrackOk ? (rtcMuted ? 'Published (Muted)' : 'Published (Live)') : 'Not Published'}</strong></div>
                  <div><span className="text-slate-500 block">Remote Audio Subscribed</span><strong>{remoteAudioTracks} track(s)</strong></div>
                  <div><span className="text-slate-500 block">Audio Input Level</span><strong>{(audioLevel * 100).toFixed(0)}%</strong></div>
                  <div><span className="text-slate-500 block">AI TTS Publication</span><strong>{diag.ttsStatus}</strong></div>
                </>
              )}
              <div className="sm:col-span-2"><span className="text-slate-500 block">Last Transcript</span><strong className="telugu-text">{diag.lastTranscript}</strong></div>
              <div className="sm:col-span-2"><span className="text-slate-500 block">Last Audio / Network Error</span><strong className={diag.lastError !== '-' ? 'text-red-600' : ''}>{diag.lastError}</strong></div>
            </div>
          )}
        </Card>
      </main>
    </div>
  );
};
