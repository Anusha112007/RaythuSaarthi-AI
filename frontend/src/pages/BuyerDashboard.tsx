import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  CheckCircle2,
  ClipboardCheck,
  FileCheck2,
  Gavel,
  LayoutDashboard,
  Settings,
  ShieldCheck,
} from 'lucide-react';
import { DashboardLayout, NavItem } from '../layouts/DashboardLayout';
import { Button, Card, EmptyState, Modal, SkeletonRow, StatCard, StatusBadge } from '../components/UI';
import { CallRequestsPanel } from '../components/CallRequestsPanel';
import { BuyerPurchasingProfileCard, IncomingProposalsCard } from '../components/BuyerPurchasingPanel';
import { RythuBotCharacter } from '../components/RythuBot';
import { VerificationStatusPanel } from '../components/VerificationBadge';
import { useApp } from '../contexts/AppContext';
import { apiFetch, formatINR, formatKg } from '../services/api';
import { Auction, BuyerRecord, Deal } from '../types';

export const BuyerDashboard: React.FC = () => {
  const { user, lang, pushToast, lastWsEvent, wsReconnectCount } = useApp();
  const isTe = lang === 'te';
  const [tab, setTab] = useState('overview');
  const [buyer, setBuyer] = useState<BuyerRecord | null>(null);
  const [auctions, setAuctions] = useState<Auction[]>([]);
  const [myBids, setMyBids] = useState<any[]>([]);
  const [deals, setDeals] = useState<Deal[]>([]);
  const [loading, setLoading] = useState(true);
  const [revisingBid, setRevisingBid] = useState<any>(null);

  const [bidAuction, setBidAuction] = useState<Auction | null>(null);
  const [bidForm, setBidForm] = useState({
    offered_price_per_kg: '165',
    transport_responsibility: 'buyer',
    transport_deduction: '2000',
    other_deductions: '0',
    payment_method: 'RTGS',
    payment_deadline_hours: '48',
    offer_expiry_hours: '12',
    inspection_conditions: 'Physical moisture & stem check at pickup yard',
  });

  const [inspectDeal, setInspectDeal] = useState<Deal | null>(null);
  const [insForm, setInsForm] = useState({ result: 'accepted', measured_moisture_pct: '10.8', dryness_rating: 'Good', notes: '' });
  const [payDeal, setPayDeal] = useState<Deal | null>(null);
  const [payRef, setPayRef] = useState('');

  const loadAll = useCallback(async () => {
    try {
      const [me, a, d, mb] = await Promise.all([
        apiFetch<BuyerRecord>('/api/buyers/me'),
        apiFetch<Auction[]>('/api/auctions'),
        apiFetch<Deal[]>('/api/deals'),
        apiFetch<any[]>('/api/buyers/me/bids').catch(() => []),
      ]);
      setBuyer(me);
      setAuctions(a);
      setDeals(d);
      setMyBids(mb);
    } catch (e: any) {
      pushToast(e.message || 'Failed loading buyer workspace', 'error');
    } finally {
      setLoading(false);
    }
  }, [pushToast]);

  useEffect(() => {
    loadAll();
  }, [loadAll, lastWsEvent?.ts, wsReconnectCount]);

  const submitBid = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!bidAuction) return;
    try {
      if (revisingBid) {
        await apiFetch(`/api/auctions/${bidAuction.id}/bids/${revisingBid.id}`, {
          method: 'PUT',
          body: JSON.stringify({
            offered_price_per_kg: Number(bidForm.offered_price_per_kg),
            transport_deduction: Number(bidForm.transport_deduction || 0),
            other_deductions: Number(bidForm.other_deductions || 0),
            payment_method: bidForm.payment_method,
            payment_deadline_hours: Number(bidForm.payment_deadline_hours),
            inspection_conditions: bidForm.inspection_conditions,
            reason: 'Buyer revised bid from dashboard',
          }),
        });
        pushToast('Bid revised & synced to Farmer Dashboard!', 'success');
      } else {
        await apiFetch(`/api/auctions/${bidAuction.id}/bids`, {
          method: 'POST',
          body: JSON.stringify({
            offered_price_per_kg: Number(bidForm.offered_price_per_kg),
            transport_responsibility: bidForm.transport_responsibility,
            transport_deduction: Number(bidForm.transport_deduction || 0),
            other_deductions: Number(bidForm.other_deductions || 0),
            payment_method: bidForm.payment_method,
            payment_deadline_hours: Number(bidForm.payment_deadline_hours),
            offer_expiry_hours: Number(bidForm.offer_expiry_hours),
            inspection_conditions: bidForm.inspection_conditions,
          }),
        });
        pushToast('Bid submitted & synced live to Farmer Dashboard!', 'success');
      }
      setBidAuction(null);
      setRevisingBid(null);
      await loadAll();
    } catch (err: any) {
      pushToast(err.message || 'Bid submission failed', 'error');
    }
  };

  const toggleOptIn = async () => {
    if (!buyer) return;
    try {
      const updated = await apiFetch<BuyerRecord>('/api/buyers/me/preferences', {
        method: 'PATCH',
        body: JSON.stringify({ call_opt_in: !buyer.call_opt_in }),
      });
      setBuyer(updated);
      pushToast(`Automated call opt-in ${updated.call_opt_in ? 'enabled' : 'disabled'}.`, 'success');
    } catch (e: any) {
      pushToast(e.message, 'error');
    }
  };

  const confirmDeal = async (dealId: string) => {
    try {
      await apiFetch(`/api/deals/${dealId}/confirm`, {
        method: 'POST',
        body: JSON.stringify({ acknowledged_inspection_condition: true }),
      });
      pushToast('Deal terms confirmed!', 'success');
      await loadAll();
    } catch (e: any) {
      pushToast(e.message, 'error');
    }
  };

  const submitInspection = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!inspectDeal) return;
    try {
      await apiFetch(`/api/deals/${inspectDeal.id}/inspection`, {
        method: 'POST',
        body: JSON.stringify({
          result: insForm.result,
          measured_moisture_pct: Number(insForm.measured_moisture_pct),
          dryness_rating: insForm.dryness_rating,
          notes: insForm.notes,
        }),
      });
      pushToast('Physical inspection recorded.', 'success');
      setInspectDeal(null);
      await loadAll();
    } catch (err: any) {
      pushToast(err.message, 'error');
    }
  };

  const submitPayment = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!payDeal) return;
    try {
      await apiFetch(`/api/deals/${payDeal.id}/payments`, {
        method: 'POST',
        body: JSON.stringify({
          amount: payDeal.net_amount,
          payment_method: payDeal.payment_method,
          reference_id: payRef,
          status: 'confirmed',
        }),
      });
      pushToast('Payment confirmed & deal completed!', 'success');
      setPayDeal(null);
      setPayRef('');
      await loadAll();
    } catch (err: any) {
      pushToast(err.message, 'error');
    }
  };

  const requestCallToFarmer = async (auction: Auction) => {
    if (!buyer) return;
    try {
      const existing = myBids.find((b) => b.auction_id === auction.id && b.status === 'active');
      const res = await apiFetch('/api/call-requests', {
        method: 'POST',
        body: JSON.stringify({
          auction_id: auction.id,
          farmer_id: auction.farmer_id,
          buyer_id: buyer.id,
          bid_id: existing?.id,
          initiated_by_role: 'buyer',
          note: 'Buyer requested a 3-way AI broker call to discuss terms',
        }),
      });
      pushToast(
        res.duplicate
          ? `Call request ${res.call_request.request_code} is already pending.`
          : `3-way call request ${res.call_request.request_code} sent to Farmer!`,
        'success'
      );
      await loadAll();
    } catch (e: any) {
      pushToast(e.message || 'Could not send call request', 'error');
    }
  };

  const calcGross = bidAuction ? Number(bidForm.offered_price_per_kg || 0) * bidAuction.lot.quantity_kg : 0;
  const calcNet = calcGross - Number(bidForm.transport_deduction || 0) - Number(bidForm.other_deductions || 0);

  const navItems: NavItem[] = [
    { id: 'overview', label: isTe ? 'అవలోకనం' : 'Overview', icon: <LayoutDashboard className="h-4 w-4" /> },
    { id: 'auctions', label: isTe ? 'అర్హమైన వేలాలు' : 'Eligible Auctions', icon: <Gavel className="h-4 w-4" />, badge: auctions.length },
    { id: 'deals', label: isTe ? 'గెలిచిన ఒప్పందాలు' : 'Won Deals & Inspection', icon: <FileCheck2 className="h-4 w-4" />, badge: deals.length },
    { id: 'profile', label: isTe ? 'ధృవీకరణ & ప్రొఫైల్' : 'Verification & Opt-In', icon: <Settings className="h-4 w-4" /> },
  ];

  return (
    <DashboardLayout
      title={buyer?.business_name || user?.full_name || (isTe ? 'కొనుగోలుదారు పోర్టల్' : 'Buyer Workspace')}
      subtitle={isTe ? 'ధృవీకరించబడిన కొనుగోలుదారు పోర్టల్ • గోప్యమైన బిడ్డింగ్' : 'Verified agricultural buyer portal • Confidential bidding enabled'}
      navItems={navItems}
      activeTab={tab}
      onSelectTab={setTab}
    >
      {loading ? (
        <SkeletonRow count={4} />
      ) : (
        <>
          {buyer && buyer.verification_status !== 'approved' && (
            <div className="mb-5 rounded-2xl border border-amber-300 bg-amber-50 p-4 text-sm text-amber-900">
              <strong>Account Verification {buyer.verification_status.toUpperCase()}:</strong> Admin approval is required before placing bids or receiving automated calls.
            </div>
          )}

          {tab === 'overview' && (
            <div className="space-y-6">
              <VerificationStatusPanel role="buyer" onStatusChange={loadAll} />
              <Card className="flex flex-wrap items-center justify-between gap-4 border-2 border-[#69C9E8] bg-[#E6F6FC]/70">
                <div className="flex items-center gap-4">
                  <RythuBotCharacter state="greeting" variant="buyer" size="sm" className="shrink-0" />
                  <div>
                    <span className="inline-flex rounded-full bg-[#3FA3C6] px-2.5 py-0.5 text-[10px] font-extrabold uppercase tracking-wider text-white">
                      {isTe ? 'బయ్యర్ రైతుసారథి' : 'Buyer RythuSaarathi'}
                    </span>
                    <h2 className="mt-1 font-display text-xl font-bold text-[#283B2A]">
                      {isTe ? 'స్మార్ట్ పంట కొనుగోలు' : 'Smart Crop Procurement'}
                    </h2>
                    <p className="text-xs font-semibold text-[#5F705D]">
                      {isTe ? 'మీకు అవసరమైన పంట, పరిమాణం & బడ్జెట్ చెబితే ధృవీకరించబడిన రైతు & FPO ప్రతిపాదనలను పొందండి.' : 'Tell RythuSaarathi your required crop, quantity & budget to receive verified Farmer and FPO proposals.'}
                    </p>
                  </div>
                </div>
                <Link to="/voice?role=buyer">
                  <Button variant="blue" size="sm">{isTe ? 'బయ్యర్ రైతుసారథితో మాట్లాడండి' : 'Talk to Buyer RythuSaarathi'}</Button>
                </Link>
              </Card>
              <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
                <StatCard label={isTe ? 'ధృవీకరణ' : 'Verification'} value={buyer?.verification_status.toUpperCase() || '—'} icon={<ShieldCheck className="h-5 w-5" />} />
                <StatCard
                  label={isTe ? 'నమ్మక స్కోరు' : 'Reliability Score'}
                  value={
                    buyer && (buyer.completed_deals_count > 0 || buyer.cancelled_deals_count > 0)
                      ? `${buyer.reliability_score}/100`
                      : 'NEW'
                  }
                  icon={<CheckCircle2 className="h-5 w-5" />}
                />
                <StatCard label={isTe ? 'మీ వేలాలు' : 'Your Auctions'} value={auctions.length} icon={<Gavel className="h-5 w-5" />} accent="amber" />
                <StatCard label={isTe ? 'పూర్తైన ఒప్పందాలు' : 'Completed Deals'} value={buyer?.completed_deals_count || 0} icon={<ClipboardCheck className="h-5 w-5" />} />
              </div>
              <CallRequestsPanel role="buyer" />
              <BuyerPurchasingProfileCard onProfileSaved={loadAll} />
              <IncomingProposalsCard
                onOpenBidForAuctionId={(aid) => {
                  const found = auctions.find((a) => a.id === aid);
                  if (found) {
                    const existing = myBids.find((b) => b.auction_id === aid && b.status === 'active');
                    setRevisingBid(existing || null);
                    setBidAuction(found);
                  } else {
                    loadAll();
                  }
                }}
              />
              <Card>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h2 className="text-base font-bold">Open Crop Auctions &amp; Farmer Voice Requests</h2>
                  <Button size="sm" variant="outline" onClick={loadAll}>Refresh Live Feed</Button>
                </div>
                <div className="mt-4 space-y-3">
                  {auctions.length === 0 ? (
                    <p className="rounded-xl bg-canvas p-4 text-sm text-slate-600 dark:bg-[#0e1714] dark:text-slate-300">
                      No farmer invitations or auctions yet for your account. Once a matching farmer sends you a proposal (based on your Purchasing Profile), it will appear right here.
                    </p>
                  ) : (
                    auctions.map((a) => (
                      <div key={a.id} className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-sage-light/70 bg-canvas p-3.5 dark:border-emerald-900 dark:bg-[#0e1714]">
                        <div className="min-w-0">
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="font-mono text-[11px] font-bold text-forest dark:text-emerald-400">{a.auction_code}</span>
                            <span className="font-bold">{a.lot.crop_name_en} — {a.lot.variety_name}</span>
                            <StatusBadge status={a.status} />
                            {buyer && a.participants?.some((p) => p.buyer_id === buyer.id) && (
                              <span className="rounded-full bg-amber-100 px-2 py-0.5 text-[10px] font-bold text-amber-900">Invited</span>
                            )}
                          </div>
                          <p className="mt-0.5 text-xs text-slate-500">
                            {formatKg(a.lot.quantity_kg)} • {a.lot.village}, {a.lot.district} • Declared: {a.lot.declared_quality}
                            {a.lot.expected_price_per_kg ? ` • Expected: ${formatINR(a.lot.expected_price_per_kg)}/kg` : ''}
                            {a.lot.farmer_name ? ` • Farmer: ${a.lot.farmer_name}` : ''}
                          </p>
                        </div>
                        <div className="flex flex-wrap gap-2">
                          {['OPEN', 'COLLECTING_BIDS', 'COUNTER_BIDDING', 'AWAITING_FARMER_SELECTION'].includes(a.status) && (() => {
                            const existing = myBids.find((b) => b.auction_id === a.id && b.status === 'active');
                            return existing ? (
                              <Button
                                size="sm"
                                variant="amber"
                                onClick={() => {
                                  setRevisingBid(existing);
                                  setBidForm({
                                    ...bidForm,
                                    offered_price_per_kg: String(existing.offered_price_per_kg),
                                    transport_deduction: String(existing.transport_deduction),
                                    other_deductions: String(existing.other_deductions),
                                  });
                                  setBidAuction(a);
                                }}
                              >
                                Revise Bid ({formatINR(existing.net_amount)})
                              </Button>
                            ) : (
                              <Button size="sm" onClick={() => { setRevisingBid(null); setBidAuction(a); }}>Submit Bid</Button>
                            );
                          })()}
                          {buyer && ['OPEN', 'COLLECTING_BIDS', 'COUNTER_BIDDING', 'AWAITING_FARMER_SELECTION'].includes(a.status) && (
                            <>
                              <Button size="sm" variant="outline" onClick={() => requestCallToFarmer(a)}>
                                Request Call
                              </Button>
                              <a
                                href={`/voice/buyer/${a.id}/${buyer.id}`}
                                target="_blank"
                                rel="noreferrer"
                                className="inline-flex items-center rounded-lg border border-forest/40 px-3 py-1.5 text-xs font-bold text-forest hover:bg-forest-soft dark:text-emerald-300"
                              >
                                Voice Bid
                              </a>
                            </>
                          )}
                        </div>
                      </div>
                    ))
                  )}
                </div>
              </Card>
            </div>
          )}

          {tab === 'auctions' && (
            <div className="grid gap-4 md:grid-cols-2">
              {auctions.length === 0 ? (
                <EmptyState icon={<Gavel className="h-6 w-6" />} title="No open auctions" description="Verified buyers see confirmed open lots here." />
              ) : (
                auctions.map((a) => (
                  <Card key={a.id}>
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <span className="text-xs font-bold text-forest">{a.auction_code}</span>
                        <h3 className="text-base font-extrabold">{a.lot.crop_name_en} — {a.lot.variety_name}</h3>
                        <p className="text-xs text-slate-500">{a.lot.village}, {a.lot.district}</p>
                      </div>
                      <StatusBadge status={a.status} />
                    </div>
                    <dl className="mt-3 grid grid-cols-2 gap-2 text-xs">
                      <div><dt className="text-slate-500">Full-Lot Quantity</dt><dd className="font-bold">{formatKg(a.lot.quantity_kg)}</dd></div>
                      <div><dt className="text-slate-500">Quality (Declared)</dt><dd className="font-semibold">{a.lot.declared_quality}</dd></div>
                    </dl>
                    <p className="mt-2 text-[11px] text-amberwarm">Note: Quality is farmer-declared, pending physical inspection. Competitor bids are strictly confidential.</p>
                    {['OPEN', 'COLLECTING_BIDS', 'COUNTER_BIDDING', 'AWAITING_FARMER_SELECTION'].includes(a.status) && (
                      <Button size="sm" className="mt-4 w-full" onClick={() => setBidAuction(a)}>Place Full-Lot Bid</Button>
                    )}
                  </Card>
                ))
              )}
            </div>
          )}

          {tab === 'deals' && (
            <div className="space-y-4">
              {deals.length === 0 ? (
                <EmptyState icon={<FileCheck2 className="h-6 w-6" />} title="No won deals yet" description="When a farmer selects your offer, the deal confirmation and inspection workflow appears here." />
              ) : (
                deals.map((d) => (
                  <Card key={d.id}>
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div>
                        <div className="flex items-center gap-2"><span className="font-extrabold text-forest">{d.deal_token_code}</span><StatusBadge status={d.status} /></div>
                        <p className="mt-1 text-sm font-semibold">{d.crop_name_en} ({d.variety_name}) • {formatKg(d.agreed_quantity_kg)}</p>
                        <p className="text-xs text-slate-500">Farmer: {d.farmer_name} ({d.farmer_location}) • Agreed Net: <strong>{formatINR(d.net_amount)}</strong></p>
                      </div>
                      <div className="flex flex-wrap gap-2">
                        {d.status === 'AWAITING_CONFIRMATION' && !d.buyer_confirmed_at && (
                          <Button size="sm" variant="amber" onClick={() => confirmDeal(d.id)}>Confirm Terms</Button>
                        )}
                        <Link to={`/conference/${d.id}`}>
                          <Button size="sm" variant="outline">3-Way Conference</Button>
                        </Link>
                        {['CONDITIONALLY_CONFIRMED', 'INSPECTION_PENDING'].includes(d.status) && (
                          <Button size="sm" onClick={() => setInspectDeal(d)}>Record Physical Inspection</Button>
                        )}
                        {['PRODUCE_ACCEPTED', 'PICKUP_SCHEDULED', 'PAYMENT_PENDING'].includes(d.status) && (
                          <Button size="sm" onClick={() => setPayDeal(d)}>Confirm Payment Reference</Button>
                        )}
                      </div>
                    </div>
                  </Card>
                ))
              )}
            </div>
          )}

          {tab === 'profile' && buyer && (
            <Card className="max-w-2xl space-y-5">
              <div>
                <h2 className="text-lg font-extrabold">{buyer.business_name}</h2>
                <p className="text-xs text-slate-500">{buyer.business_type} • GST: {buyer.gst_number || '—'} • License: {buyer.mandi_license || '—'}</p>
              </div>
              <div className="flex items-center justify-between rounded-xl border border-sage-light p-4 dark:border-emerald-900">
                <div>
                  <p className="text-sm font-bold">Automated Voice Call Consent</p>
                  <p className="text-xs text-slate-500">Opt in to receive auction calls when matched crop lots open.</p>
                </div>
                <Button size="sm" variant={buyer.call_opt_in ? 'primary' : 'outline'} onClick={toggleOptIn}>
                  {buyer.call_opt_in ? 'Opted In ✓' : 'Opt In'}
                </Button>
              </div>
              <div>
                <h3 className="text-sm font-bold">Crop Preferences</h3>
                <div className="mt-2 space-y-2">
                  {buyer.preferences.map((pr, idx) => (
                    <div key={idx} className="rounded-xl bg-canvas p-3 text-xs dark:bg-[#0e1714]">
                      <span className="font-bold capitalize">{pr.crop_name}</span> • Qty: {formatKg(pr.min_qty_kg)} – {formatKg(pr.max_qty_kg)} • Payment: {pr.preferred_payment_hours}h
                    </div>
                  ))}
                </div>
              </div>
            </Card>
          )}
        </>
      )}

      {/* Bid Modal */}
      <Modal open={Boolean(bidAuction)} onClose={() => setBidAuction(null)} title={`Submit Full-Lot Bid — ${bidAuction?.auction_code || ''}`}>
        {bidAuction && (
          <form onSubmit={submitBid} className="space-y-3 text-sm">
            <p className="text-xs text-slate-500">Lot: <strong>{formatKg(bidAuction.lot.quantity_kg)}</strong> {bidAuction.lot.variety_name}</p>
            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label className="mb-1 block text-xs font-bold uppercase text-slate-600">Price per kg (₹)</label>
                <input type="number" required min="1" step="0.5" value={bidForm.offered_price_per_kg} onChange={(e) => setBidForm({ ...bidForm, offered_price_per_kg: e.target.value })} className="w-full rounded-xl border border-sage-light px-3 py-2 dark:border-emerald-800 dark:bg-[#0e1714]" />
              </div>
              <div>
                <label className="mb-1 block text-xs font-bold uppercase text-slate-600">Transport Deduction (₹)</label>
                <input type="number" min="0" value={bidForm.transport_deduction} onChange={(e) => setBidForm({ ...bidForm, transport_deduction: e.target.value })} className="w-full rounded-xl border border-sage-light px-3 py-2 dark:border-emerald-800 dark:bg-[#0e1714]" />
              </div>
              <div>
                <label className="mb-1 block text-xs font-bold uppercase text-slate-600">Other Deductions (₹)</label>
                <input type="number" min="0" value={bidForm.other_deductions} onChange={(e) => setBidForm({ ...bidForm, other_deductions: e.target.value })} className="w-full rounded-xl border border-sage-light px-3 py-2 dark:border-emerald-800 dark:bg-[#0e1714]" />
              </div>
              <div>
                <label className="mb-1 block text-xs font-bold uppercase text-slate-600">Payment Method</label>
                <select value={bidForm.payment_method} onChange={(e) => setBidForm({ ...bidForm, payment_method: e.target.value })} className="w-full rounded-xl border border-sage-light px-3 py-2 dark:border-emerald-800 dark:bg-[#0e1714]">
                  <option>RTGS</option><option>NEFT / Bank Transfer</option><option>UPI / IMPS</option>
                </select>
              </div>
            </div>
            <div className="rounded-xl bg-forest-soft p-3 text-xs text-forest dark:bg-emerald-950 dark:text-emerald-300">
              <p>Gross: <strong>{formatINR(calcGross)}</strong></p>
              <p className="mt-0.5 text-sm font-extrabold">Farmer Net Earnings: {formatINR(calcNet)}</p>
            </div>
            <Button type="submit" className="w-full">Confirm & Submit Genuine Bid</Button>
          </form>
        )}
      </Modal>

      {/* Inspection Modal */}
      <Modal open={Boolean(inspectDeal)} onClose={() => setInspectDeal(null)} title={`Record Physical Inspection — ${inspectDeal?.deal_token_code || ''}`}>
        <form onSubmit={submitInspection} className="space-y-3 text-sm">
          <select value={insForm.result} onChange={(e) => setInsForm({ ...insForm, result: e.target.value })} className="w-full rounded-xl border border-sage-light px-3 py-2 dark:border-emerald-800 dark:bg-[#0e1714]">
            <option value="accepted">Accept Produce as Agreed</option>
            <option value="renegotiate">Request Renegotiation (Dual Approval Required)</option>
            <option value="rejected">Reject / Open Dispute</option>
          </select>
          <input type="number" step="0.1" placeholder="Measured moisture %" value={insForm.measured_moisture_pct} onChange={(e) => setInsForm({ ...insForm, measured_moisture_pct: e.target.value })} className="w-full rounded-xl border border-sage-light px-3 py-2 dark:border-emerald-800 dark:bg-[#0e1714]" />
          <textarea rows={3} placeholder="Inspection notes..." value={insForm.notes} onChange={(e) => setInsForm({ ...insForm, notes: e.target.value })} className="w-full rounded-xl border border-sage-light px-3 py-2 dark:border-emerald-800 dark:bg-[#0e1714]" />
          <Button type="submit" className="w-full">Save Inspection Record</Button>
        </form>
      </Modal>

      {/* Payment Confirmation Modal */}
      <Modal open={Boolean(payDeal)} onClose={() => setPayDeal(null)} title={`Confirm Payment — ${payDeal?.deal_token_code || ''}`}>
        {payDeal && (
          <form onSubmit={submitPayment} className="space-y-3 text-sm">
            <p>Amount due: <strong className="text-forest">{formatINR(payDeal.net_amount)}</strong> via {payDeal.payment_method}</p>
            <input required placeholder="Bank UTR / RTGS / UPI Reference ID" value={payRef} onChange={(e) => setPayRef(e.target.value)} className="w-full rounded-xl border border-sage-light px-3 py-2 dark:border-emerald-800 dark:bg-[#0e1714]" />
            <Button type="submit" className="w-full">Record Payment Confirmation</Button>
          </form>
        )}
      </Modal>
    </DashboardLayout>
  );
};
