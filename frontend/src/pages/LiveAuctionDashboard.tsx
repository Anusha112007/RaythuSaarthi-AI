import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Activity, ExternalLink, Gavel, Mic, Radio, RefreshCw, Users } from 'lucide-react';
import { PublicNavbar } from '../components/PublicNavbar';
import { Button, Card, EmptyState, SkeletonRow, StatusBadge } from '../components/UI';
import { CallRequestsPanel } from '../components/CallRequestsPanel';
import { useApp } from '../contexts/AppContext';
import { apiFetch, formatKg } from '../services/api';

export const LiveAuctionDashboard: React.FC = () => {
  const { lastWsEvent } = useApp();
  const [auctions, setAuctions] = useState<any[]>([]);
  const [sysStatus, setSysStatus] = useState<any>(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    try {
      const [list, st] = await Promise.all([
        apiFetch('/api/voice/active-auctions/public'),
        apiFetch('/api/system/status'),
      ]);
      setAuctions(list);
      setSysStatus(st);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load, lastWsEvent?.ts]);

  return (
    <div className="min-h-screen bg-[#f7f4ec] dark:bg-[#0b1411]">
      <PublicNavbar />
      <main className="mx-auto max-w-7xl px-4 py-10 sm:px-6 lg:px-8">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <p className="inline-flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-forest dark:text-emerald-400">
              <Radio className="h-3.5 w-3.5 animate-pulse" /> Real-Time WebSocket Feed
            </p>
            <h1 className="mt-1 text-3xl font-extrabold text-[#12261e] dark:text-white">
              Live Voice Auction Dashboard
            </h1>
            <p className="mt-1 text-sm text-slate-600 dark:text-slate-300">
              Monitor active auctions and launch independent Buyer Voice sessions in separate browser tabs.
            </p>
          </div>
          <div className="flex gap-2">
            <Button variant="outline" size="sm" onClick={load}><RefreshCw className="h-4 w-4" /> Refresh</Button>
            <Link to="/voice"><Button size="sm"><Mic className="h-4 w-4" /> Start Farmer Voice</Button></Link>
          </div>
        </div>

        {/* Live Engine Status Bar */}
        {sysStatus && (
          <div className="mt-6 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {[
              { label: 'AI Reasoning LLM', val: sysStatus.integrations?.gemini?.model, mode: sysStatus.integrations?.gemini?.mode },
              { label: 'Speech-to-Text', val: sysStatus.integrations?.stt?.engine, mode: sysStatus.integrations?.stt?.mode },
              { label: 'Text-to-Speech', val: sysStatus.integrations?.tts?.engine, mode: sysStatus.integrations?.tts?.mode },
              { label: '3-Way WebRTC Audio', val: 'LiveKit Room', mode: sysStatus.integrations?.livekit?.mode },
            ].map((item) => (
              <Card key={item.label} className="p-4">
                <p className="text-[10px] font-bold uppercase tracking-wider text-slate-500">{item.label}</p>
                <div className="mt-1 flex items-center justify-between gap-2">
                  <span className="truncate text-sm font-extrabold">{item.val || '—'}</span>
                  <StatusBadge status={item.mode === 'live' ? 'ACTIVE' : 'PENDING'} />
                </div>
              </Card>
            ))}
          </div>
        )}

        {/* Live Call Requests & Conference Rooms */}
        <div className="mt-6">
          <CallRequestsPanel role="admin" title="Active Call Requests & 3-Way Conferences" />
        </div>

        {/* Active Auctions */}
        <div className="mt-8">
          {loading ? (
            <SkeletonRow count={3} />
          ) : auctions.length === 0 ? (
            <EmptyState
              icon={<Gavel className="h-6 w-6" />}
              title="No active voice auctions yet"
              description="Start a farmer voice conversation to confirm a crop lot and automatically match 3 buyers."
              action={<Link to="/voice"><Button>Start AI Voice Conversation</Button></Link>}
            />
          ) : (
            <div className="grid gap-6 lg:grid-cols-2">
              {auctions.map((a) => (
                <Card key={a.id} className="p-6">
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div>
                      <span className="font-mono text-xs font-bold text-forest dark:text-emerald-400">{a.auction_code}</span>
                      <h2 className="mt-1 text-xl font-extrabold text-[#12261e] dark:text-white">
                        {a.crop} — {a.variety}
                      </h2>
                      <p className="text-xs text-slate-500">
                        {formatKg(a.quantity_kg)} • {a.village}, {a.district} • Round {a.round}
                      </p>
                    </div>
                    <StatusBadge status={a.status} />
                  </div>

                  <div className="mt-4 flex items-center gap-4 border-y border-[#ece7d8] py-3 text-xs font-semibold dark:border-emerald-950">
                    <span className="inline-flex items-center gap-1.5"><Users className="h-4 w-4 text-forest" /> {a.participants.length} Matched Buyers</span>
                    <span className="inline-flex items-center gap-1.5"><Activity className="h-4 w-4 text-amberwarm" /> {a.bids_count} Bids Submitted</span>
                  </div>

                  <div className="mt-4">
                    <p className="text-[11px] font-bold uppercase tracking-wide text-slate-500">
                      Independent Buyer Voice Sessions (Open in separate tabs)
                    </p>
                    <div className="mt-2 space-y-2">
                      {a.participants.map((p: any) => (
                        <div key={p.buyer_id} className="flex flex-wrap items-center justify-between gap-2 rounded-xl bg-canvas px-3.5 py-2.5 text-xs dark:bg-[#0b1411]">
                          <div>
                            <p className="font-bold text-[#12261e] dark:text-white">{p.business_name}</p>
                            <p className="text-[11px] text-slate-500">{p.city} • {p.invitation_status.replace(/_/g, ' ')}</p>
                          </div>
                          <Link
                            to={`/voice/buyer/${a.id}/${p.buyer_id}`}
                            target="_blank"
                            className="inline-flex items-center gap-1 rounded-lg bg-forest px-3 py-1.5 font-bold text-white hover:bg-forest-dark"
                          >
                            <Mic className="h-3 w-3" /> Open Buyer Voice <ExternalLink className="h-3 w-3" />
                          </Link>
                        </div>
                      ))}
                    </div>
                  </div>
                </Card>
              ))}
            </div>
          )}
        </div>
      </main>
    </div>
  );
};
