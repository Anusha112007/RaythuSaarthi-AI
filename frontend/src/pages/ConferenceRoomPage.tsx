import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { Room, RoomEvent, Track } from 'livekit-client';
import {
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  Download,
  Mic,
  MicOff,
  PhoneOff,
  Radio,
  Users,
  Volume2,
} from 'lucide-react';
import { PublicNavbar } from '../components/PublicNavbar';
import { VoiceOrb, AgentStage } from '../components/VoiceOrb';
import { Button, Card, StatusBadge } from '../components/UI';
import { useApp } from '../contexts/AppContext';
import { apiFetch, downloadPdfWithAuth, formatINR, formatKg } from '../services/api';

export const ConferenceRoomPage: React.FC = () => {
  const { dealId } = useParams();
  const { user, pushToast } = useApp();
  const [deal, setDeal] = useState<any>(null);
  const [role, setRole] = useState<'farmer' | 'buyer'>(user?.role === 'buyer' ? 'buyer' : 'farmer');
  const [joined, setJoined] = useState(false);
  const [muted, setMuted] = useState(false);
  const [stage, setStage] = useState<AgentStage>('idle');
  const [participants, setParticipants] = useState<string[]>([]);
  const [audioLevel, setAudioLevel] = useState(0);
  const [errorMsg, setErrorMsg] = useState('');
  const [moderatorText, setModeratorText] = useState('');
  const [sessionId, setSessionId] = useState<string | null>(null);
  const roomRef = useRef<Room | null>(null);
  const audioContainerRef = useRef<HTMLDivElement | null>(null);
  const ttsAudioRef = useRef<HTMLAudioElement | null>(null);

  const loadDeal = useCallback(async () => {
    if (!dealId) return;
    try {
      const d = await apiFetch(`/api/deals/${dealId}`);
      setDeal(d);
    } catch {
      // Fallback: try public verify if viewer is unauthenticated demo participant
      try {
        const list = await apiFetch('/api/voice/active-auctions/public');
        void list;
      } catch {
        // ignore
      }
      setErrorMsg('Sign in as the participating Farmer, Buyer, or Admin to load full private deal terms.');
    }
  }, [dealId]);

  useEffect(() => {
    loadDeal();
    return () => {
      roomRef.current?.disconnect();
    };
  }, [loadDeal]);

  const joinRoom = async () => {
    if (!dealId) return;
    setErrorMsg('');
    setStage('connecting');
    try {
      const tok = await apiFetch('/api/voice/conference/token', {
        method: 'POST',
        body: JSON.stringify({ deal_id: dealId, role, display_name: user?.full_name || `${role.toUpperCase()} Participant` }),
      });
      if (tok.mode !== 'live' || !tok.token || !tok.url) {
        setStage('connection_failed');
        setErrorMsg(tok.notice || 'LiveKit credentials missing. Use separate confirmation actions below as fallback.');
        return;
      }
      const room = new Room({ adaptiveStream: true, dynacast: true });
      room.on(RoomEvent.ParticipantConnected, () => {
        setParticipants([room.localParticipant.name || role, ...Array.from(room.remoteParticipants.values()).map((p) => p.name || p.identity)]);
      });
      room.on(RoomEvent.ParticipantDisconnected, () => {
        setParticipants([room.localParticipant.name || role, ...Array.from(room.remoteParticipants.values()).map((p) => p.name || p.identity)]);
      });
      room.on(RoomEvent.ActiveSpeakersChanged, (speakers) => {
        const maxLvl = speakers.reduce((m, s) => Math.max(m, s.audioLevel || 0), 0);
        setAudioLevel(Math.min(1, maxLvl * 1.6));
      });
      room.on(RoomEvent.TrackSubscribed, (track) => {
        if (track.kind === Track.Kind.Audio && audioContainerRef.current) {
          const el = track.attach();
          el.autoplay = true;
          audioContainerRef.current.appendChild(el);
        }
      });

      await room.connect(tok.url, tok.token);
      await room.localParticipant.setMicrophoneEnabled(true);
      roomRef.current = room;
      setParticipants([room.localParticipant.name || role, ...Array.from(room.remoteParticipants.values()).map((p) => p.name || p.identity)]);
      setJoined(true);
      setStage('conference_active');
      pushToast(`Joined live 3-way audio room: ${tok.room}`, 'success');

      // Spin up AI Moderator context
      const sess = await apiFetch('/api/voice/session', {
        method: 'POST',
        body: JSON.stringify({ agent_role: 'deal', language: 'te', mode: 'demo', deal_id: dealId, speak_greeting: true }),
      });
      setSessionId(sess.session_id);
      setModeratorText(sess.greeting);
      if (sess.tts?.audio_base64 && ttsAudioRef.current) {
        ttsAudioRef.current.src = `data:${sess.tts.mime_type || 'audio/wav'};base64,${sess.tts.audio_base64}`;
        ttsAudioRef.current.play().catch(() => {});
      }
    } catch (e: any) {
      setStage('connection_failed');
      setErrorMsg(e.message || 'Could not connect to LiveKit audio room. Verify microphone permissions.');
    }
  };

  const leaveRoom = () => {
    roomRef.current?.disconnect();
    roomRef.current = null;
    setJoined(false);
    setStage('idle');
    setAudioLevel(0);
  };

  const toggleMute = async () => {
    if (!roomRef.current) return;
    const next = !muted;
    await roomRef.current.localParticipant.setMicrophoneEnabled(!next);
    setMuted(next);
  };

  const confirmAgreement = async (party: 'farmer' | 'buyer') => {
    if (!dealId) return;
    try {
      const updated = await apiFetch(`/api/deals/${dealId}/confirm`, {
        method: 'POST',
        body: JSON.stringify({ party, acknowledged_inspection_condition: true }),
      });
      setDeal(updated);
      pushToast(`${party.toUpperCase()} confirmation recorded!`, 'success');
      if (updated.status === 'CONDITIONALLY_CONFIRMED') setStage('deal_confirmed');
    } catch (e: any) {
      pushToast(e.message || 'Confirmation failed', 'error');
    }
  };

  const askModeratorSummary = async () => {
    if (!sessionId) return;
    setStage('processing');
    try {
      const res = await apiFetch('/api/voice/converse', {
        method: 'POST',
        body: JSON.stringify({
          session_id: sessionId,
          message: 'Please summarize the exact deal price, quantity, transport deduction, net amount, and inspection conditionality in Telugu.',
          with_tts: true,
        }),
      });
      setModeratorText(res.reply);
      if (res.tts?.audio_base64 && ttsAudioRef.current) {
        ttsAudioRef.current.src = `data:${res.tts.mime_type || 'audio/wav'};base64,${res.tts.audio_base64}`;
        ttsAudioRef.current.play().catch(() => {});
      }
      setStage('conference_active');
    } catch (e: any) {
      pushToast(e.message, 'error');
      setStage('conference_active');
    }
  };

  return (
    <div className="min-h-screen bg-[#f7f4ec] dark:bg-[#0b1411]">
      <PublicNavbar />
      <div ref={audioContainerRef} className="hidden" />
      <audio ref={ttsAudioRef} className="hidden" />

      <main className="mx-auto max-w-6xl px-4 py-8 sm:px-6 lg:px-8">
        <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
          <div>
            <Link to="/live" className="inline-flex items-center gap-1.5 text-xs font-semibold text-forest hover:underline">
              <ArrowLeft className="h-3.5 w-3.5" /> Back to Live Auctions
            </Link>
            <h1 className="mt-1 text-2xl font-extrabold text-[#12261e] dark:text-white sm:text-3xl">
              3-Way Voice Confirmation Room
            </h1>
            <p className="text-xs text-slate-600 dark:text-slate-400">
              Real LiveKit WebRTC shared audio room — Farmer + Selected Buyer + RythuBid AI Broker.
            </p>
          </div>
          {deal && <StatusBadge status={deal.status} />}
        </div>

        {errorMsg && (
          <div className="mb-5 flex items-start gap-2.5 rounded-2xl border border-amber-300 bg-amber-50 p-4 text-xs text-amber-900 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-200">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{errorMsg}</span>
          </div>
        )}

        <div className="grid gap-6 lg:grid-cols-12">
          <Card className="flex flex-col items-center justify-between p-8 lg:col-span-7">
            <div className="flex w-full items-center justify-between">
              <span className="inline-flex items-center gap-1.5 rounded-full bg-forest/10 px-3 py-1 text-xs font-bold text-forest dark:bg-emerald-950 dark:text-emerald-300">
                <Radio className={`h-3.5 w-3.5 ${joined ? 'animate-pulse' : ''}`} />
                {joined ? 'Live WebRTC Connected' : 'Not Connected'}
              </span>
              <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-slate-500">
                <Users className="h-4 w-4" /> {participants.length} in room
              </span>
            </div>

            <div className="my-10 flex flex-col items-center">
              <VoiceOrb stage={stage} audioLevel={audioLevel} size="lg" />
              <p className="mt-5 text-sm font-bold text-[#12261e] dark:text-white">
                {joined ? `Room: rythubid-deal-${deal?.deal_token_code || ''}` : 'Choose your role and join the shared audio room'}
              </p>
              {participants.length > 0 && (
                <div className="mt-3 flex flex-wrap justify-center gap-2">
                  {participants.map((p, i) => (
                    <span key={i} className="rounded-full border border-sage px-3 py-1 text-xs font-semibold">
                      {p}
                    </span>
                  ))}
                </div>
              )}
            </div>

            {moderatorText && (
              <div className="mb-5 w-full rounded-2xl border border-sage-light bg-canvas p-4 text-sm telugu-text dark:border-emerald-900 dark:bg-[#0e1714]">
                <p className="mb-1 flex items-center gap-1.5 text-[10px] font-bold uppercase text-forest">
                  <Volume2 className="h-3.5 w-3.5" /> AI Broker Moderator
                </p>
                {moderatorText}
              </div>
            )}

            <div className="flex flex-wrap items-center justify-center gap-3">
              {!joined ? (
                <>
                  <select
                    value={role}
                    onChange={(e) => setRole(e.target.value as 'farmer' | 'buyer')}
                    className="rounded-xl border border-sage-light bg-white px-3 py-2.5 text-sm font-semibold dark:border-emerald-800 dark:bg-[#0e1714]"
                  >
                    <option value="farmer">Join as Farmer</option>
                    <option value="buyer">Join as Selected Buyer</option>
                  </select>
                  <Button size="lg" onClick={joinRoom}>
                    <Mic className="h-4 w-4" /> Join Shared Audio Room
                  </Button>
                </>
              ) : (
                <>
                  <Button variant={muted ? 'amber' : 'outline'} onClick={toggleMute}>
                    {muted ? <MicOff className="h-4 w-4" /> : <Mic className="h-4 w-4" />}
                    {muted ? 'Unmute Mic' : 'Mute Mic'}
                  </Button>
                  <Button variant="secondary" onClick={askModeratorSummary}>
                    <Volume2 className="h-4 w-4" /> AI Read Agreed Terms
                  </Button>
                  <Button variant="danger" onClick={leaveRoom}>
                    <PhoneOff className="h-4 w-4" /> Leave Room
                  </Button>
                </>
              )}
            </div>
          </Card>

          <div className="space-y-5 lg:col-span-5">
            <Card>
              <h2 className="text-base font-extrabold">Deal Terms & Independent Confirmation</h2>
              {deal ? (
                <div className="mt-4 space-y-3 text-sm">
                  <dl className="space-y-2">
                    <div className="flex justify-between"><dt className="text-slate-500">Token</dt><dd className="font-bold text-forest">{deal.deal_token_code}</dd></div>
                    <div className="flex justify-between"><dt className="text-slate-500">Crop</dt><dd className="font-bold">{deal.crop_name_en} — {deal.variety_name}</dd></div>
                    <div className="flex justify-between"><dt className="text-slate-500">Quantity</dt><dd className="font-bold tabular-nums">{formatKg(deal.agreed_quantity_kg)}</dd></div>
                    <div className="flex justify-between"><dt className="text-slate-500">Gross</dt><dd className="tabular-nums">{formatINR(deal.gross_amount)}</dd></div>
                    <div className="flex justify-between"><dt className="text-slate-500">Transport Deduction</dt><dd className="text-red-600 tabular-nums">− {formatINR(deal.transport_deduction)}</dd></div>
                    <div className="flex justify-between border-t border-sage-light pt-2 text-base font-extrabold text-forest dark:border-emerald-900">
                      <dt>Expected Net</dt>
                      <dd className="tabular-nums">{formatINR(deal.net_amount)}</dd>
                    </div>
                  </dl>
                  <p className="rounded-xl bg-amber-50 p-2.5 text-[11px] text-amber-900 dark:bg-amber-950/40 dark:text-amber-200">
                    Conditional upon physical quality inspection. Token is NOT proof of payment or delivery.
                  </p>
                  <div className="grid grid-cols-2 gap-2 pt-1">
                    <Button size="sm" variant={deal.farmer_confirmed_at ? 'secondary' : 'primary'} disabled={Boolean(deal.farmer_confirmed_at)} onClick={() => confirmAgreement('farmer')}>
                      <CheckCircle2 className="h-3.5 w-3.5" /> {deal.farmer_confirmed_at ? 'Farmer Confirmed' : 'Confirm Farmer'}
                    </Button>
                    <Button size="sm" variant={deal.buyer_confirmed_at ? 'secondary' : 'amber'} disabled={Boolean(deal.buyer_confirmed_at)} onClick={() => confirmAgreement('buyer')}>
                      <CheckCircle2 className="h-3.5 w-3.5" /> {deal.buyer_confirmed_at ? 'Buyer Confirmed' : 'Confirm Buyer'}
                    </Button>
                  </div>
                  {deal.status === 'CONDITIONALLY_CONFIRMED' && (
                    <Button className="w-full" variant="outline" onClick={() => downloadPdfWithAuth(`/api/deals/${deal.id}/token.pdf`, `${deal.deal_token_code}.pdf`)}>
                      <Download className="h-4 w-4" /> Download Conditional Deal Token PDF
                    </Button>
                  )}
                </div>
              ) : (
                <p className="mt-3 text-sm text-slate-500">Sign in to inspect terms or use the room controls.</p>
              )}
            </Card>
          </div>
        </div>
      </main>
    </div>
  );
};
