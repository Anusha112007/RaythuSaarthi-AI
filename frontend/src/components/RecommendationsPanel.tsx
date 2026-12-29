import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Activity,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Info,
  Mic,
  PhoneCall,
  RefreshCw,
  Send,
  ShieldCheck,
  Sparkles,
} from 'lucide-react';
import { Button, Card, Modal, StatusBadge } from './UI';
import { RythuBotEmptyState } from './RythuBot';
import { useApp } from '../contexts/AppContext';
import { apiFetch, formatINR, formatKg } from '../services/api';

interface Props {
  lots: Array<{ id: string; variety_name: string; crop_name_en: string; quantity_kg: number }>;
  onProposalSent?: () => void;
}

export const RecommendationsPanel: React.FC<Props> = ({ lots, onProposalSent }) => {
  const { lastWsEvent, wsReconnectCount, pushToast } = useApp();
  const [selectedLotId, setSelectedLotId] = useState<string>('');
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(false);
  const [sendingId, setSendingId] = useState<string | null>(null);
  const [detailBuyer, setDetailBuyer] = useState<any>(null);
  const [compareOpen, setCompareOpen] = useState(false);
  const [diagOpen, setDiagOpen] = useState(false);

  const load = useCallback(async (lotId?: string) => {
    setLoading(true);
    try {
      const target = lotId || selectedLotId;
      const qs = target ? `?lot_id=${encodeURIComponent(target)}` : '';
      const res = await apiFetch(`/api/recommendations${qs}`);
      setData(res);
      if (!selectedLotId && res.lot_id) setSelectedLotId(res.lot_id);
    } catch (e: any) {
      pushToast(e.message || 'Could not load registered buyer recommendations', 'error');
    } finally {
      setLoading(false);
    }
  }, [selectedLotId, pushToast]);

  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [lastWsEvent?.ts, wsReconnectCount, lots.length]);

  const sendProposal = async (buyerIds: string[], label: string) => {
    if (!data?.lot_id) return;
    setSendingId(buyerIds.length === 1 ? buyerIds[0] : 'ALL');
    try {
      const res = await apiFetch('/api/proposals', {
        method: 'POST',
        body: JSON.stringify({
          lot_id: data.lot_id,
          buyer_ids: buyerIds,
          message: `Proposal for ${formatKg(data.lot_summary?.quantity_kg || 0)} ${data.lot_summary?.variety_name || ''}`,
        }),
      });
      pushToast(`Proposal sent to ${res.sent_count} buyer(s) — Auction ${res.auction_code}!`, 'success');
      await load(data.lot_id);
      onProposalSent?.();
    } catch (e: any) {
      pushToast(e.message || `Failed sending proposal to ${label}`, 'error');
    } finally {
      setSendingId(null);
    }
  };

  const requestCall = async (buyer: any) => {
    if (!buyer.auction_id && !data?.auction_id) {
      pushToast('Send a proposal first before requesting a negotiation call.', 'info');
      return;
    }
    try {
      const res = await apiFetch('/api/call-requests', {
        method: 'POST',
        body: JSON.stringify({
          auction_id: buyer.auction_id || data.auction_id,
          lot_id: data.lot_id,
          buyer_id: buyer.buyer_id,
          initiated_by_role: 'farmer',
          note: 'Farmer requested a 3-way negotiation call',
        }),
      });
      pushToast(
        res.duplicate
          ? `Call request ${res.call_request.request_code} is already pending.`
          : `Call request ${res.call_request.request_code} sent to ${buyer.business_name}!`,
        'success'
      );
    } catch (e: any) {
      pushToast(e.message || 'Could not request call', 'error');
    }
  };

  const recs: any[] = data?.recommended_buyers || [];
  const diag = data?.diagnostics;

  return (
    <Card className="border-emerald-200 dark:border-emerald-900">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <Sparkles className="h-4 w-4 text-forest dark:text-emerald-400" />
            <h2 className="text-base font-extrabold">Recommended Registered Buyers</h2>
            <span className="rounded-full bg-forest/10 px-2 py-0.5 text-[10px] font-bold text-forest dark:bg-emerald-950 dark:text-emerald-300">
              {recs.length} match{recs.length === 1 ? '' : 'es'}
            </span>
          </div>
          <p className="mt-0.5 text-xs text-slate-500">
            Dynamically matched from ALL registered buyer accounts in the database (never hardcoded).
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {lots.length > 0 && (
            <select
              value={selectedLotId}
              onChange={(e) => {
                setSelectedLotId(e.target.value);
                load(e.target.value);
              }}
              aria-label="Select crop listing"
              className="rounded-lg border border-sage-light bg-white px-2.5 py-1.5 text-xs font-semibold dark:border-emerald-800 dark:bg-[#0e1714]"
            >
              {lots.map((l) => (
                <option key={l.id} value={l.id}>
                  {l.crop_name_en} — {l.variety_name} ({formatKg(l.quantity_kg)})
                </option>
              ))}
            </select>
          )}
          <Button size="sm" variant="outline" onClick={() => load()} disabled={loading}>
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} /> Refresh
          </Button>
          {recs.length >= 2 && (
            <Button size="sm" variant="secondary" onClick={() => setCompareOpen(true)}>
              Compare Buyers
            </Button>
          )}
          {recs.length >= 2 && (
            <Button
              size="sm"
              disabled={sendingId === 'ALL'}
              onClick={() => sendProposal(recs.map((b) => b.buyer_id), 'all matched buyers')}
            >
              <Send className="h-3.5 w-3.5" /> Send to All ({recs.length})
            </Button>
          )}
        </div>
      </div>

      {/* Empty / No-Match Honest Diagnostic Reason */}
      {!data?.has_lot ? (
        <div className="mt-4">
          <RythuBotEmptyState
            state="searching_buyers"
            variant="farmer"
            title="Ready to match verified buyers"
            description="Create or confirm a crop listing (via form or RythuSaarathi Voice) to automatically discover compatible registered buyers."
          />
        </div>
      ) : recs.length === 0 ? (
        <div className="mt-4 rounded-2xl border-2 border-[#F4C95D] bg-[#FFF6DC] p-4 text-xs text-[#283B2A]">
          <p className="font-bold">No compatible registered buyers found for {data.lot_summary?.variety_name} ({formatKg(data.lot_summary?.quantity_kg || 0)}).</p>
          <p className="mt-1">
            Reason: <strong>{diag?.no_match_reason?.replace(/_/g, ' ') || 'no compatible buyers'}</strong>.
            Total registered buyers: <strong>{diag?.total_registered_buyers ?? 0}</strong> •
            With completed purchasing profiles: <strong>{diag?.buyers_with_completed_profiles ?? 0}</strong>.
          </p>
          <p className="mt-1">
            Ensure your buyer account has completed its Purchasing Profile in the Buyer Dashboard with a compatible crop, subtype, capacity, and price range.
          </p>
        </div>
      ) : (
        <div className="mt-4 grid gap-3 md:grid-cols-2">
          {recs.map((b) => (
            <div
              key={b.buyer_id}
              className="flex flex-col justify-between rounded-2xl border border-sage-light/80 bg-canvas p-4 dark:border-emerald-900 dark:bg-[#0e1714]"
            >
              <div>
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span className="text-sm font-extrabold text-[#12261e] dark:text-white">{b.business_name}</span>
                      {b.verification_status === 'approved' ? (
                        <span className="inline-flex items-center gap-0.5 rounded-full bg-emerald-100 px-2 py-0.5 text-[10px] font-bold text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300">
                          <ShieldCheck className="h-3 w-3" /> Verified
                        </span>
                      ) : (
                        <span className="rounded-full bg-amber-100 px-2 py-0.5 text-[10px] font-bold text-amber-800 dark:bg-amber-950 dark:text-amber-300">
                          Pending Verification
                        </span>
                      )}
                    </div>
                    <p className="text-[11px] text-slate-500">
                      {b.buyer_name} • {b.city}, {b.district}
                    </p>
                  </div>
                  <span className="rounded-lg bg-forest/10 px-2 py-1 text-xs font-extrabold text-forest dark:bg-emerald-950 dark:text-emerald-300">
                    {Math.round(b.match_score)}% Match
                  </span>
                </div>

                <dl className="mt-3 grid grid-cols-2 gap-x-3 gap-y-1 text-xs">
                  <div><dt className="text-slate-500">Required Crop</dt><dd className="font-bold">{b.required_crop}</dd></div>
                  <div><dt className="text-slate-500">Accepted Variety</dt><dd className="font-semibold">{(b.accepted_varieties || []).join(', ') || 'All varieties'}</dd></div>
                  <div><dt className="text-slate-500">Purchase Capacity</dt><dd className="font-bold">{formatKg(b.purchase_capacity_kg)}</dd></div>
                  <div><dt className="text-slate-500">Budget</dt><dd className="font-bold text-forest">{b.max_price_per_kg ? `Up to ₹${b.max_price_per_kg}/kg` : 'Flexible'}</dd></div>
                  <div><dt className="text-slate-500">Transport</dt><dd className="capitalize">{String(b.transport_preference || 'buyer pickup').replace(/_/g, ' ')}</dd></div>
                  <div><dt className="text-slate-500">Availability</dt><dd className="font-semibold text-emerald-700">{b.is_available ? 'Active' : 'Paused'}</dd></div>
                </dl>

                <ul className="mt-2.5 space-y-0.5 border-t border-sage-light/50 pt-2 text-[11px] text-slate-600 dark:border-emerald-900/60 dark:text-slate-300">
                  {(b.match_reasons || []).map((r: string, idx: number) => (
                    <li key={idx} className="flex items-start gap-1">
                      <CheckCircle2 className="mt-0.5 h-3 w-3 shrink-0 text-emerald-600" /> {r}
                    </li>
                  ))}
                </ul>
              </div>

              <div className="mt-3 flex flex-wrap gap-2 pt-2">
                {b.proposal_status ? (
                  <StatusBadge status={b.proposal_status} />
                ) : (
                  <Button
                    size="sm"
                    disabled={sendingId === b.buyer_id}
                    onClick={() => sendProposal([b.buyer_id], b.business_name)}
                  >
                    <Send className="h-3.5 w-3.5" /> {sendingId === b.buyer_id ? 'Sending...' : 'Send Proposal'}
                  </Button>
                )}
                <Button size="sm" variant="outline" onClick={() => setDetailBuyer(b)}>
                  <Info className="h-3.5 w-3.5" /> Details
                </Button>
                <Link to={`/voice?prompt=${encodeURIComponent(`Tell me about recommended buyer ${b.business_name}`)}`}>
                  <Button size="sm" variant="ghost">
                    <Mic className="h-3.5 w-3.5" /> Ask AI
                  </Button>
                </Link>
                {(b.proposal_status || b.auction_id) && (
                  <Button size="sm" variant="outline" onClick={() => requestCall(b)}>
                    <PhoneCall className="h-3.5 w-3.5" /> Request Call
                  </Button>
                )}
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Collapsible Matching Diagnostics Panel */}
      {diag && (
        <div className="mt-4 overflow-hidden rounded-xl border border-sage-light/70 dark:border-emerald-900">
          <button
            type="button"
            onClick={() => setDiagOpen((v) => !v)}
            className="flex w-full items-center justify-between bg-canvas px-4 py-2.5 text-left text-xs font-bold hover:bg-emerald-50/50 dark:bg-[#0e1714]"
          >
            <span className="inline-flex items-center gap-2">
              <Activity className="h-3.5 w-3.5 text-forest" />
              Matching Diagnostics ({diag.eligible_buyers_count} matched / {diag.total_registered_buyers} registered buyers)
            </span>
            {diagOpen ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
          </button>
          {diagOpen && (
            <div className="space-y-2 border-t border-sage-light/70 bg-white p-4 text-xs dark:border-emerald-900 dark:bg-[#0b1411]">
              <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
                <div><span className="block text-slate-500">Farmer ID</span><span className="font-mono text-[10px]">{data.farmer_id}</span></div>
                <div><span className="block text-slate-500">Lot ID</span><span className="font-mono text-[10px]">{data.lot_id}</span></div>
                <div><span className="block text-slate-500">Canonical Crop / Subtype</span><strong>{data.lot_summary?.canonical_crop_slug} / {data.lot_summary?.crop_subtype}</strong></div>
                <div><span className="block text-slate-500">Profiles Completed</span><strong>{diag.buyers_with_completed_profiles} / {diag.total_registered_buyers}</strong></div>
              </div>
              {diag.excluded_buyers?.length > 0 && (
                <div className="mt-2 border-t border-sage-light/60 pt-2">
                  <p className="mb-1 font-bold text-slate-600">Excluded Buyers &amp; Reasons:</p>
                  <div className="max-h-40 space-y-1 overflow-y-auto">
                    {diag.excluded_buyers.map((ex: any) => (
                      <div key={ex.buyer_id} className="flex flex-wrap justify-between gap-2 rounded-lg bg-slate-50 px-2.5 py-1.5 text-[11px] dark:bg-slate-900/60">
                        <span className="font-semibold">{ex.business_name}</span>
                        <span className="text-slate-600 dark:text-slate-400">[{ex.reason_code}] {ex.reason}</span>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {/* Buyer Details Modal */}
      <Modal open={Boolean(detailBuyer)} onClose={() => setDetailBuyer(null)} title={detailBuyer?.business_name || 'Buyer Details'}>
        {detailBuyer && (
          <dl className="space-y-2 text-xs">
            <div className="flex justify-between"><dt className="text-slate-500">Representative</dt><dd className="font-bold">{detailBuyer.buyer_name}</dd></div>
            <div className="flex justify-between"><dt className="text-slate-500">Verification</dt><dd><StatusBadge status={detailBuyer.verification_status} /></dd></div>
            <div className="flex justify-between"><dt className="text-slate-500">Location / Region</dt><dd>{detailBuyer.city}, {detailBuyer.district} ({detailBuyer.procurement_area})</dd></div>
            <div className="flex justify-between"><dt className="text-slate-500">Crop &amp; Subtype</dt><dd className="font-bold">{detailBuyer.required_crop} ({detailBuyer.crop_subtype})</dd></div>
            <div className="flex justify-between"><dt className="text-slate-500">Accepted Varieties</dt><dd>{(detailBuyer.accepted_varieties || []).join(', ') || 'All'}</dd></div>
            <div className="flex justify-between"><dt className="text-slate-500">Purchase Capacity</dt><dd className="font-bold">{formatKg(detailBuyer.purchase_capacity_kg)}</dd></div>
            <div className="flex justify-between"><dt className="text-slate-500">Budget Range</dt><dd>{detailBuyer.max_price_per_kg ? `Up to ${formatINR(detailBuyer.max_price_per_kg)}/kg` : 'Not restricted'}</dd></div>
            <div className="flex justify-between"><dt className="text-slate-500">Quality Requirement</dt><dd className="text-right">{detailBuyer.quality_requirement}</dd></div>
            <div className="flex justify-between"><dt className="text-slate-500">Payment Preference</dt><dd>{detailBuyer.payment_preference} ({detailBuyer.preferred_payment_hours}h)</dd></div>
            <div className="flex justify-between"><dt className="text-slate-500">Reliability</dt><dd className="font-bold">{detailBuyer.reliability_score}/100</dd></div>
          </dl>
        )}
      </Modal>

      {/* Compare Buyers Modal */}
      <Modal open={compareOpen} onClose={() => setCompareOpen(false)} title="Compare Recommended Buyers" maxWidth="max-w-4xl">
        <div className="overflow-x-auto">
          <table className="w-full min-w-[600px] text-left text-xs">
            <thead>
              <tr className="border-b border-sage-light text-slate-500">
                <th className="py-2 pr-3">Buyer</th>
                <th className="py-2 pr-3">Status</th>
                <th className="py-2 pr-3">Capacity</th>
                <th className="py-2 pr-3">Budget</th>
                <th className="py-2 pr-3">Area</th>
                <th className="py-2 pr-3">Match</th>
              </tr>
            </thead>
            <tbody>
              {recs.map((b) => (
                <tr key={b.buyer_id} className="border-b border-sage-light/40">
                  <td className="py-2 pr-3 font-bold">{b.business_name}</td>
                  <td className="py-2 pr-3"><StatusBadge status={b.verification_status} /></td>
                  <td className="py-2 pr-3 tabular-nums">{formatKg(b.purchase_capacity_kg)}</td>
                  <td className="py-2 pr-3 tabular-nums">{b.max_price_per_kg ? `≤ ₹${b.max_price_per_kg}/kg` : 'Flexible'}</td>
                  <td className="py-2 pr-3">{b.procurement_area || b.district}</td>
                  <td className="py-2 pr-3 font-extrabold text-forest">{Math.round(b.match_score)}%</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Modal>
    </Card>
  );
};
