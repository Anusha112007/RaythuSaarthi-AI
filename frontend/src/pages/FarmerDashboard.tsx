import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  CheckCircle2,
  Download,
  FileCheck2,
  Gavel,
  LayoutDashboard,
  MessageSquareWarning,
  Mic,
  PackagePlus,
  Sprout,
  Volume2,
} from 'lucide-react';
import { DashboardLayout, NavItem } from '../layouts/DashboardLayout';
import { Button, Card, EmptyState, Modal, SkeletonRow, StatCard, StatusBadge } from '../components/UI';
import { CallRequestsPanel } from '../components/CallRequestsPanel';
import { RecommendationsPanel } from '../components/RecommendationsPanel';
import { RythuBotCharacter } from '../components/RythuBot';
import { VerificationBadge, VerificationStatusPanel } from '../components/VerificationBadge';
import { useApp } from '../contexts/AppContext';
import { apiFetch, downloadPdfWithAuth, formatINR, formatKg } from '../services/api';
import { Auction, BidRanking, CropInfo, CropLot, Deal } from '../types';

export const FarmerDashboard: React.FC = () => {
  const { user, t, pushToast, lastWsEvent, wsReconnectCount, lang, setSavedFarmerSessionId } = useApp();
  const [tab, setTab] = useState('overview');
  const [crops, setCrops] = useState<CropInfo[]>([]);
  const [lots, setLots] = useState<CropLot[]>([]);
  const [auctions, setAuctions] = useState<Auction[]>([]);
  const [deals, setDeals] = useState<Deal[]>([]);
  const [complaints, setComplaints] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [selectedAuction, setSelectedAuction] = useState<{ auction: Auction; rankings: BidRanking[] } | null>(null);
  const [tokenModal, setTokenModal] = useState<any>(null);

  // Create listing form state
  const [form, setForm] = useState({
    crop_slug: 'chilli',
    variety_name: 'Teja (S17)',
    input_quantity: '20',
    input_unit: 'quintal',
    village: user?.farmer?.village || 'Tenali',
    district: user?.farmer?.district || 'Guntur',
    pickup_location: user?.farmer?.default_pickup_location || 'Near Market Yard Gate 2',
    declared_quality: 'Grade A',
    dryness_status: 'Sun-dried',
    expected_price_per_kg: '162',
    preferred_payment_timing: 'Within 48 hours',
    quality_notes: '',
  });
  const [reviewOpen, setReviewOpen] = useState(false);
  const [compForm, setCompForm] = useState({ category: 'Payment Delay', subject: '', description: '' });

  const loadAll = useCallback(async () => {
    try {
      const [c, l, a, d, cm] = await Promise.all([
        apiFetch<CropInfo[]>('/api/crops'),
        apiFetch<CropLot[]>('/api/lots'),
        apiFetch<Auction[]>('/api/auctions'),
        apiFetch<Deal[]>('/api/deals'),
        apiFetch<any[]>('/api/complaints'),
      ]);
      setCrops(c);
      setLots(l);
      setAuctions(a);
      setDeals(d);
      setComplaints(cm);
    } catch (e: any) {
      pushToast(e.message || 'Failed loading farmer workspace', 'error');
    } finally {
      setLoading(false);
    }
  }, [pushToast]);

  useEffect(() => {
    loadAll();
  }, [loadAll, lastWsEvent?.ts, wsReconnectCount]);

  // Keep open bid comparison modal synchronized in real time when buyer bids arrive!
  useEffect(() => {
    if (!selectedAuction?.auction?.id) return;
    apiFetch<Auction>(`/api/auctions/${selectedAuction.auction.id}`)
      .then((full) => {
        setSelectedAuction({ auction: full, rankings: full.rankings || [] });
      })
      .catch(() => {});
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [lastWsEvent?.ts, wsReconnectCount]);

  const [voiceSession, setVoiceSession] = useState<any>(null);
  useEffect(() => {
    apiFetch('/api/voice/farmer/active-session')
      .then((res) => {
        if (res.found) {
          setVoiceSession(res);
          setSavedFarmerSessionId(res.session_id);
        }
      })
      .catch(() => {});
  }, [lastWsEvent?.ts, wsReconnectCount, setSavedFarmerSessionId]);

  const convertedKg =
    Number(form.input_quantity || 0) * (form.input_unit === 'tonne' ? 1000 : form.input_unit === 'quintal' ? 100 : 1);

  const openAuctionDetail = async (auction: Auction) => {
    try {
      const full = await apiFetch<Auction>(`/api/auctions/${auction.id}`);
      setSelectedAuction({ auction: full, rankings: full.rankings || [] });
    } catch (e: any) {
      pushToast(e.message || 'Unable to load offers', 'error');
    }
  };

  const speakSummary = (text: string) => {
    if (!('speechSynthesis' in window)) return;
    window.speechSynthesis.cancel();
    const u = new SpeechSynthesisUtterance(text);
    u.lang = lang === 'te' ? 'te-IN' : 'en-IN';
    window.speechSynthesis.speak(u);
  };

  const handleCreateLotAndStart = async (startNow: boolean) => {
    try {
      const lot = await apiFetch<CropLot>('/api/lots', {
        method: 'POST',
        body: JSON.stringify({
          ...form,
          input_quantity: Number(form.input_quantity),
          expected_price_per_kg: form.expected_price_per_kg ? Number(form.expected_price_per_kg) : null,
        }),
      });
      await apiFetch(`/api/lots/${lot.id}/confirm`, { method: 'POST' });
      if (startNow) {
        const auc = await apiFetch<Auction>('/api/auctions', {
          method: 'POST',
          body: JSON.stringify({ lot_id: lot.id, duration_hours: 24, max_buyers: 3, auto_match: true }),
        });
        pushToast(`Listing created & Auction ${auc.auction_code} matched ${auc.participants_count} buyers!`, 'success');
      } else {
        pushToast('Crop listing saved and confirmed!', 'success');
      }
      setReviewOpen(false);
      await loadAll();
      setTab('auctions');
    } catch (e: any) {
      pushToast(e.message || 'Could not create listing', 'error');
    }
  };

  const handleSelectBid = async (auctionId: string, bidId?: string, rejectAll = false) => {
    try {
      const res = await apiFetch(`/api/auctions/${auctionId}/select`, {
        method: 'POST',
        body: JSON.stringify({ bid_id: bidId, reject_all: rejectAll }),
      });
      pushToast(rejectAll ? 'All offers rejected.' : `Buyer selected! Deal ${res.deal?.deal_token_code} created.`, 'success');
      setSelectedAuction(null);
      await loadAll();
      if (!rejectAll) setTab('deals');
    } catch (e: any) {
      pushToast(e.message || 'Selection failed', 'error');
    }
  };

  const handleConfirmDeal = async (dealId: string) => {
    try {
      await apiFetch(`/api/deals/${dealId}/confirm`, {
        method: 'POST',
        body: JSON.stringify({ acknowledged_inspection_condition: true }),
      });
      pushToast('Terms confirmed!', 'success');
      await loadAll();
    } catch (e: any) {
      pushToast(e.message || 'Confirmation failed', 'error');
    }
  };

  const openToken = async (dealId: string) => {
    try {
      const tok = await apiFetch(`/api/deals/${dealId}/token`);
      setTokenModal(tok);
    } catch (e: any) {
      pushToast(e.message || 'Could not fetch deal token', 'error');
    }
  };

  const requestThreeWayCall = async (auctionId: string, buyerId: string, bidId?: string) => {
    try {
      const res = await apiFetch('/api/call-requests', {
        method: 'POST',
        body: JSON.stringify({
          auction_id: auctionId,
          buyer_id: buyerId,
          bid_id: bidId,
          initiated_by_role: 'farmer',
          note: 'Farmer requested a 3-way AI broker negotiation call',
        }),
      });
      pushToast(
        res.duplicate
          ? `Call request ${res.call_request.request_code} is already pending.`
          : `3-way call request ${res.call_request.request_code} sent to Buyer!`,
        'success'
      );
      await loadAll();
    } catch (e: any) {
      pushToast(e.message || 'Could not send call request', 'error');
    }
  };

  const submitComplaint = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await apiFetch('/api/complaints', { method: 'POST', body: JSON.stringify(compForm) });
      pushToast('Support request submitted.', 'success');
      setCompForm({ category: 'Payment Delay', subject: '', description: '' });
      await loadAll();
    } catch (err: any) {
      pushToast(err.message || 'Failed submitting complaint', 'error');
    }
  };

  const activeAuctionsCount = auctions.filter((a) => ['OPEN', 'COLLECTING_BIDS', 'COUNTER_BIDDING', 'AWAITING_FARMER_SELECTION'].includes(a.status)).length;
  const totalOffers = auctions.reduce((s, a) => s + a.active_bids_count, 0);

  const isTe = lang === 'te';
  const navItems: NavItem[] = [
    { id: 'overview', label: isTe ? 'అవలోకనం' : 'Overview', icon: <LayoutDashboard className="h-4 w-4" /> },
    { id: 'create', label: t('createListing'), icon: <PackagePlus className="h-4 w-4" /> },
    { id: 'listings', label: t('activeListings'), icon: <Sprout className="h-4 w-4" />, badge: lots.length },
    { id: 'auctions', label: t('activeAuctions'), icon: <Gavel className="h-4 w-4" />, badge: activeAuctionsCount },
    { id: 'deals', label: t('dealHistory'), icon: <FileCheck2 className="h-4 w-4" />, badge: deals.length },
    { id: 'support', label: t('supportComplaints'), icon: <MessageSquareWarning className="h-4 w-4" /> },
  ];

  const currentCrop = crops.find((c) => c.slug === form.crop_slug);

  return (
    <DashboardLayout
      title={`${t('farmerDashWelcome')}, ${user?.full_name.split(' ')[0]}`}
      subtitle={`${user?.farmer?.village || 'Guntur'}, ${user?.farmer?.district || 'Andhra Pradesh'} • ${isTe ? 'తెలుగు-మొదటి విక్రేత పోర్టల్' : 'Telugu-first seller workspace'}`}
      navItems={navItems}
      activeTab={tab}
      onSelectTab={setTab}
    >
      {loading ? (
        <SkeletonRow count={4} />
      ) : (
        <>
          {tab === 'overview' && (
            <div className="space-y-6">
              <VerificationStatusPanel role="farmer" onStatusChange={loadAll} />
              <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
                <StatCard label={isTe ? 'పంట లిస్టింగ్స్' : 'Crop Listings'} value={lots.length} icon={<Sprout className="h-5 w-5" />} />
                <StatCard label={isTe ? 'నడుస్తున్న వేలాలు' : 'Active Auctions'} value={activeAuctionsCount} icon={<Gavel className="h-5 w-5" />} accent="amber" />
                <StatCard label={isTe ? 'వచ్చిన ఆఫర్లు' : 'Competing Offers'} value={totalOffers} icon={<CheckCircle2 className="h-5 w-5" />} />
                <StatCard label={isTe ? 'డీల్ టోకెన్లు' : 'Deal Tokens'} value={deals.length} icon={<FileCheck2 className="h-5 w-5" />} />
              </div>

              <CallRequestsPanel role="farmer" />

              <RecommendationsPanel lots={lots} onProposalSent={loadAll} />

              <div className="grid gap-4 md:grid-cols-2">
                <Card className="flex flex-col justify-between border-2 border-[#76B947] bg-[#E8F2DC]/70">
                  <div className="flex items-start gap-4">
                    <RythuBotCharacter state="greeting" variant="farmer" size="sm" className="shrink-0" />
                    <div>
                      <span className="inline-flex rounded-full bg-[#367C39] px-2.5 py-0.5 text-[10px] font-extrabold uppercase tracking-wider text-white">
                        {isTe ? 'రైతుసారథి వాయిస్ విక్రయం' : 'RythuSaarathi Voice Selling'}
                      </span>
                      <h2 className="mt-1.5 font-display text-2xl font-bold text-[#283B2A]">{t('startVoiceCall')}</h2>
                      <p className="mt-1 text-sm font-semibold text-[#5F705D]">
                        {isTe ? 'తెలుగు లేదా ఇంగ్లీష్‌లో మాట్లాడి పంట వివరాలు నమోదు చేయండి మరియు నికర ఆఫర్లను పోల్చుకోండి.' : 'Speak in Telugu or English to list produce and review net buyer offers.'}
                      </p>
                    </div>
                  </div>
                  <div className="mt-5 flex flex-wrap gap-3">
                    <Link to="/voice">
                      <Button variant="primary" size="md">
                        <Mic className="h-4 w-4" />
                        {voiceSession
                          ? (isTe ? `రైతుసారథి కొనసాగించండి (${voiceSession.unread_events?.length || 0} కొత్తవి)` : `Resume RythuSaarathi (${voiceSession.unread_events?.length || 0} new)`)
                          : t('startVoiceCall')}
                      </Button>
                    </Link>
                    <Button variant="outline" onClick={() => setTab('create')}>
                      {isTe ? '+ ఫారమ్ ద్వారా నమోదు' : '+ Create via Form'}
                    </Button>
                  </div>
                </Card>

                <Card>
                  <h2 className="text-base font-bold text-charcoal dark:text-white">{isTe ? 'త్వరిత ఆఫర్ సమీక్ష' : 'Quick Offer Review'}</h2>
                  {auctions.filter((a) => a.active_bids_count > 0).length === 0 ? (
                    <p className="mt-3 text-sm text-slate-500">
                      {isTe ? 'ఇంకా ఆఫర్లు రాలేదు. కొనుగోలుదారులను కనుగొనడానికి పంట వివరాలు నమోదు చేయండి.' : 'No offers received yet. Create a lot to match verified buyers.'}
                    </p>
                  ) : (
                    <div className="mt-3 space-y-2.5">
                      {auctions.filter((a) => a.active_bids_count > 0).slice(0, 3).map((a) => (
                        <div key={a.id} className="flex items-center justify-between gap-2 rounded-xl bg-canvas p-3 dark:bg-[#0e1714]">
                          <div className="min-w-0">
                            <p className="truncate text-sm font-bold">{a.lot.variety_name} • {formatKg(a.lot.quantity_kg)}</p>
                            <p className="text-xs text-slate-500">{a.auction_code} • {a.active_bids_count} bids</p>
                          </div>
                          <Button size="sm" onClick={() => openAuctionDetail(a)}>Compare Net</Button>
                        </div>
                      ))}
                    </div>
                  )}
                </Card>
              </div>
            </div>
          )}

          {tab === 'create' && (
            <Card className="max-w-3xl">
              <h2 className="text-xl font-extrabold text-charcoal dark:text-white">Create Crop Listing</h2>
              <p className="mt-1 text-xs text-slate-500">Weights are normalized automatically to kilograms on the server. Quality is recorded as farmer-declared.</p>
              <div className="mt-5 grid gap-4 sm:grid-cols-2">
                <div>
                  <label className="mb-1 block text-xs font-bold uppercase text-slate-600">Crop</label>
                  <select
                    value={form.crop_slug}
                    onChange={(e) => {
                      const slug = e.target.value;
                      const cr = crops.find((x) => x.slug === slug);
                      setForm({ ...form, crop_slug: slug, variety_name: cr?.varieties[0]?.name_en || '' });
                    }}
                    className="w-full rounded-xl border border-sage-light px-3 py-2.5 text-sm dark:border-emerald-800 dark:bg-[#0e1714]"
                  >
                    {crops.map((c) => <option key={c.slug} value={c.slug}>{c.name_en} ({c.name_te})</option>)}
                  </select>
                </div>
                <div>
                  <label className="mb-1 block text-xs font-bold uppercase text-slate-600">Variety</label>
                  <select
                    value={form.variety_name}
                    onChange={(e) => setForm({ ...form, variety_name: e.target.value })}
                    className="w-full rounded-xl border border-sage-light px-3 py-2.5 text-sm dark:border-emerald-800 dark:bg-[#0e1714]"
                  >
                    {(currentCrop?.varieties || []).map((v) => <option key={v.name_en} value={v.name_en}>{v.name_en}</option>)}
                  </select>
                </div>
                <div>
                  <label className="mb-1 block text-xs font-bold uppercase text-slate-600">Quantity</label>
                  <input type="number" min="0.1" step="0.1" value={form.input_quantity} onChange={(e) => setForm({ ...form, input_quantity: e.target.value })} className="w-full rounded-xl border border-sage-light px-3 py-2.5 text-sm dark:border-emerald-800 dark:bg-[#0e1714]" />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-bold uppercase text-slate-600">Unit</label>
                  <select value={form.input_unit} onChange={(e) => setForm({ ...form, input_unit: e.target.value })} className="w-full rounded-xl border border-sage-light px-3 py-2.5 text-sm dark:border-emerald-800 dark:bg-[#0e1714]">
                    <option value="quintal">Quintal (100 kg)</option>
                    <option value="kg">Kilogram (kg)</option>
                    <option value="tonne">Tonne (1,000 kg)</option>
                  </select>
                </div>
                <div className="sm:col-span-2 rounded-xl bg-forest-soft px-4 py-2.5 text-sm font-bold text-forest dark:bg-emerald-950 dark:text-emerald-300">
                  Normalized Weight Preview: {formatKg(convertedKg)}
                </div>
                <div>
                  <label className="mb-1 block text-xs font-bold uppercase text-slate-600">Village</label>
                  <input value={form.village} onChange={(e) => setForm({ ...form, village: e.target.value })} className="w-full rounded-xl border border-sage-light px-3 py-2.5 text-sm dark:border-emerald-800 dark:bg-[#0e1714]" />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-bold uppercase text-slate-600">District</label>
                  <input value={form.district} onChange={(e) => setForm({ ...form, district: e.target.value })} className="w-full rounded-xl border border-sage-light px-3 py-2.5 text-sm dark:border-emerald-800 dark:bg-[#0e1714]" />
                </div>
                <div className="sm:col-span-2">
                  <label className="mb-1 block text-xs font-bold uppercase text-slate-600">Pickup Location</label>
                  <input value={form.pickup_location} onChange={(e) => setForm({ ...form, pickup_location: e.target.value })} className="w-full rounded-xl border border-sage-light px-3 py-2.5 text-sm dark:border-emerald-800 dark:bg-[#0e1714]" />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-bold uppercase text-slate-600">Declared Quality</label>
                  <select value={form.declared_quality} onChange={(e) => setForm({ ...form, declared_quality: e.target.value })} className="w-full rounded-xl border border-sage-light px-3 py-2.5 text-sm dark:border-emerald-800 dark:bg-[#0e1714]">
                    <option value="Grade A">Grade A (Sun-dried, uniform)</option>
                    <option value="Standard">Standard</option>
                    <option value="Mixed / Fair">Mixed / Fair</option>
                  </select>
                </div>
                <div>
                  <label className="mb-1 block text-xs font-bold uppercase text-slate-600">Expected Price (₹ / kg)</label>
                  <input type="number" min="1" value={form.expected_price_per_kg} onChange={(e) => setForm({ ...form, expected_price_per_kg: e.target.value })} className="w-full rounded-xl border border-sage-light px-3 py-2.5 text-sm dark:border-emerald-800 dark:bg-[#0e1714]" />
                </div>
              </div>
              <div className="mt-6 flex justify-end">
                <Button onClick={() => setReviewOpen(true)}>Review & Confirm Listing →</Button>
              </div>
            </Card>
          )}

          {tab === 'listings' && (
            <div className="space-y-4">
              {lots.length === 0 ? (
                <EmptyState icon={<Sprout className="h-6 w-6" />} title="No crop listings yet" description="Create your first crop listing to connect with verified buyers." action={<Button onClick={() => setTab('create')}>Create Listing</Button>} />
              ) : (
                <div className="grid gap-4 md:grid-cols-2">
                  {lots.map((l) => (
                    <Card key={l.id}>
                      <div className="flex items-start justify-between gap-2">
                        <div>
                          <h3 className="text-base font-extrabold">{l.crop_name_en} — {l.variety_name}</h3>
                          <p className="text-xs text-slate-500">{l.village}, {l.district}</p>
                        </div>
                        <StatusBadge status={l.status} />
                      </div>
                      <dl className="mt-3 grid grid-cols-2 gap-2 text-xs">
                        <div><dt className="text-slate-500">Quantity</dt><dd className="font-bold tabular-nums">{formatKg(l.quantity_kg)}</dd></div>
                        <div><dt className="text-slate-500">Expected Price</dt><dd className="font-bold tabular-nums">{l.expected_price_per_kg ? `${formatINR(l.expected_price_per_kg)}/kg` : 'Open'}</dd></div>
                        <div><dt className="text-slate-500">Quality</dt><dd className="font-semibold">{l.declared_quality}</dd></div>
                        <div><dt className="text-slate-500">Payment</dt><dd className="font-semibold">{l.preferred_payment_timing}</dd></div>
                      </dl>
                      {l.status === 'confirmed' && (
                        <Button
                          size="sm"
                          className="mt-4 w-full"
                          onClick={async () => {
                            try {
                              await apiFetch('/api/auctions', { method: 'POST', body: JSON.stringify({ lot_id: l.id, duration_hours: 24, max_buyers: 3, auto_match: true }) });
                              pushToast('Auction opened & buyers matched!', 'success');
                              await loadAll();
                              setTab('auctions');
                            } catch (e: any) {
                              pushToast(e.message, 'error');
                            }
                          }}
                        >
                          Open Auction & Match 3 Buyers
                        </Button>
                      )}
                    </Card>
                  ))}
                </div>
              )}
            </div>
          )}

          {tab === 'auctions' && (
            <div className="space-y-4">
              {auctions.length === 0 ? (
                <EmptyState icon={<Gavel className="h-6 w-6" />} title="No auctions running" description="Confirm a crop lot to invite verified buyers." />
              ) : (
                auctions.map((a) => (
                  <Card key={a.id} className="flex flex-wrap items-center justify-between gap-4">
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="text-sm font-extrabold text-forest dark:text-emerald-300">{a.auction_code}</span>
                        <StatusBadge status={a.status} />
                      </div>
                      <h3 className="mt-1 text-base font-bold">{a.lot.crop_name_en} — {a.lot.variety_name} ({formatKg(a.lot.quantity_kg)})</h3>
                      <p className="text-xs text-slate-500">
                        Matched buyers: {a.participants_count} • Active bids: {a.active_bids_count} • Round {a.auction_round}
                      </p>
                    </div>
                    <Button size="sm" onClick={() => openAuctionDetail(a)}>
                      Compare {a.active_bids_count} Offers
                    </Button>
                  </Card>
                ))
              )}
            </div>
          )}

          {tab === 'deals' && (
            <div className="space-y-4">
              {deals.length === 0 ? (
                <EmptyState icon={<FileCheck2 className="h-6 w-6" />} title="No deal tokens yet" description="Select a buyer offer to begin confirmation and generate a Conditional Deal Token." />
              ) : (
                deals.map((d) => (
                  <Card key={d.id}>
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div>
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="text-base font-extrabold text-forest dark:text-emerald-300">{d.deal_token_code}</span>
                          <StatusBadge status={d.status} />
                        </div>
                        <p className="mt-1 text-sm font-semibold">{d.crop_name_en} ({d.variety_name}) • {formatKg(d.agreed_quantity_kg)} → {d.buyer_name}</p>
                        <p className="text-xs text-slate-500">Net Earnings: <strong className="text-charcoal dark:text-white">{formatINR(d.net_amount)}</strong> (Gross {formatINR(d.gross_amount)} − Transport {formatINR(d.transport_deduction)})</p>
                      </div>
                      <div className="flex flex-wrap gap-2">
                        {d.status === 'AWAITING_CONFIRMATION' && !d.farmer_confirmed_at && d.seller_type !== 'FPO' && (
                          <Button size="sm" variant="amber" onClick={() => handleConfirmDeal(d.id)}>Confirm Terms</Button>
                        )}
                        {d.seller_type === 'FPO' ? (
                          <span className="inline-flex items-center rounded-lg bg-emerald-50 px-2.5 py-1.5 text-[11px] font-bold text-emerald-800 dark:bg-emerald-950/40 dark:text-emerald-300">
                            FPO handles conference
                          </span>
                        ) : (
                          <Link to={`/conference/${d.id}`}>
                            <Button size="sm" variant="outline">3-Way Conference</Button>
                          </Link>
                        )}
                        <Button size="sm" variant="outline" onClick={() => openToken(d.id)}>View Token & QR</Button>
                        <Button
                          size="sm"
                          variant="secondary"
                          onClick={() => downloadPdfWithAuth(`/api/deals/${d.id}/token.pdf`, `${d.deal_token_code}.pdf`).catch((e) => pushToast(e.message, 'error'))}
                        >
                          <Download className="h-3.5 w-3.5" /> PDF
                        </Button>
                      </div>
                    </div>
                  </Card>
                ))
              )}
            </div>
          )}

          {tab === 'support' && (
            <div className="grid gap-6 lg:grid-cols-2">
              <Card>
                <h2 className="text-base font-bold">Raise a Support Request or Dispute</h2>
                <form onSubmit={submitComplaint} className="mt-4 space-y-3">
                  <select value={compForm.category} onChange={(e) => setCompForm({ ...compForm, category: e.target.value })} className="w-full rounded-xl border border-sage-light px-3 py-2 text-sm dark:border-emerald-800 dark:bg-[#0e1714]">
                    <option>Payment Delay</option>
                    <option>Quality Dispute</option>
                    <option>Weighment Clarification</option>
                    <option>Buyer Withdrawal</option>
                  </select>
                  <input required placeholder="Subject" value={compForm.subject} onChange={(e) => setCompForm({ ...compForm, subject: e.target.value })} className="w-full rounded-xl border border-sage-light px-3 py-2 text-sm dark:border-emerald-800 dark:bg-[#0e1714]" />
                  <textarea required rows={3} placeholder="Describe the issue clearly..." value={compForm.description} onChange={(e) => setCompForm({ ...compForm, description: e.target.value })} className="w-full rounded-xl border border-sage-light px-3 py-2 text-sm dark:border-emerald-800 dark:bg-[#0e1714]" />
                  <Button type="submit" className="w-full">Submit Request</Button>
                </form>
              </Card>
              <Card>
                <h2 className="text-base font-bold">Your Requests</h2>
                <div className="mt-3 space-y-2.5">
                  {complaints.length === 0 ? <p className="text-sm text-slate-500">No complaints recorded.</p> : complaints.map((c) => (
                    <div key={c.id} className="rounded-xl bg-canvas p-3 dark:bg-[#0e1714]">
                      <div className="flex items-center justify-between"><span className="text-sm font-bold">{c.subject}</span><StatusBadge status={c.status} /></div>
                      <p className="mt-1 text-xs text-slate-500">{c.category} • {c.description}</p>
                    </div>
                  ))}
                </div>
              </Card>
            </div>
          )}
        </>
      )}

      {/* Review confirmation modal */}
      <Modal open={reviewOpen} onClose={() => setReviewOpen(false)} title="Confirm Crop Listing Details">
        <dl className="space-y-2 text-sm">
          <div className="flex justify-between"><dt className="text-slate-500">Crop & Variety</dt><dd className="font-bold">{form.crop_slug} — {form.variety_name}</dd></div>
          <div className="flex justify-between"><dt className="text-slate-500">Normalized Weight</dt><dd className="font-bold text-forest">{formatKg(convertedKg)}</dd></div>
          <div className="flex justify-between"><dt className="text-slate-500">Pickup Location</dt><dd className="font-semibold">{form.pickup_location}</dd></div>
          <div className="flex justify-between"><dt className="text-slate-500">Expected Price/kg</dt><dd className="font-bold">{form.expected_price_per_kg ? formatINR(form.expected_price_per_kg) : 'Open'}</dd></div>
        </dl>
        <div className="mt-5 flex flex-col gap-2 sm:flex-row">
          <Button className="flex-1" onClick={() => handleCreateLotAndStart(true)}>Confirm & Start Buyer Auction</Button>
          <Button variant="outline" onClick={() => handleCreateLotAndStart(false)}>Save Only</Button>
        </div>
      </Modal>

      {/* Net-ranked offers modal */}
      <Modal
        open={Boolean(selectedAuction)}
        onClose={() => setSelectedAuction(null)}
        title={`Net-Ranked Buyer Offers — ${selectedAuction?.auction.auction_code || ''}`}
        maxWidth="max-w-3xl"
      >
        {selectedAuction && (
          <div className="space-y-4">
            <p className="text-xs text-slate-500">
              Ranked strictly by <strong>Net Earnings = Gross − Transport − Other Deductions</strong>. Payment deadline and buyer reliability are displayed separately so you decide what suits you best.
            </p>
            {selectedAuction.rankings.length === 0 ? (
              <p className="py-6 text-center text-sm text-slate-500">No active bids received yet.</p>
            ) : (
              selectedAuction.rankings.map((b) => (
                <div
                  key={b.bid_id}
                  className={`rounded-2xl border p-4 ${b.rank === 1 ? 'border-forest bg-forest-soft/60 dark:border-emerald-600 dark:bg-emerald-950/50' : 'border-sage-light dark:border-emerald-900'}`}
                >
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <span className="text-xs font-extrabold uppercase text-forest dark:text-emerald-300">Rank #{b.rank} • {b.buyer_name}</span>
                      <p className="text-xs text-slate-500">{b.buyer_city} • Reliability {b.buyer_reliability_score}/100 • {b.payment_method} within {b.payment_deadline_hours}h</p>
                    </div>
                    <div className="text-right">
                      <p className="text-xl font-extrabold text-forest tabular-nums dark:text-emerald-300">{formatINR(b.net_amount)}</p>
                      <p className="text-[11px] text-slate-500">Expected Net Earnings</p>
                    </div>
                  </div>
                  <div className="mt-3 flex flex-wrap gap-4 border-t border-sage-light/60 pt-2.5 text-xs text-slate-600 dark:border-emerald-900/60 dark:text-slate-300">
                    <span>Rate: <strong>{formatINR(b.offered_price_per_kg)}/kg</strong></span>
                    <span>Gross: <strong>{formatINR(b.gross_amount)}</strong></span>
                    <span>Transport deduction: <strong className="text-red-600">−{formatINR(b.transport_deduction)}</strong></span>
                    <span>Other: <strong>−{formatINR(b.other_deductions)}</strong></span>
                  </div>
                  <div className="mt-3 flex flex-wrap gap-2">
                    {['OPEN', 'COLLECTING_BIDS', 'COUNTER_BIDDING', 'AWAITING_FARMER_SELECTION'].includes(selectedAuction.auction.status) && (
                      <Button size="sm" onClick={() => handleSelectBid(selectedAuction.auction.id, b.bid_id)}>
                        {t('selectOffer')}
                      </Button>
                    )}
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => requestThreeWayCall(selectedAuction.auction.id, b.buyer_id, b.bid_id)}
                    >
                      Request 3-Way Call
                    </Button>
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() => speakSummary(`${b.buyer_name} offered ${b.offered_price_per_kg} rupees per kg. After ${b.transport_deduction} rupees transport deduction, your net earnings are ${b.net_amount} rupees.`)}
                    >
                      <Volume2 className="h-3.5 w-3.5" /> Read Aloud
                    </Button>
                  </div>
                </div>
              ))
            )}
            {selectedAuction.rankings.length > 0 && ['OPEN', 'COLLECTING_BIDS', 'AWAITING_FARMER_SELECTION'].includes(selectedAuction.auction.status) && (
              <div className="flex justify-end border-t border-sage-light/60 pt-3">
                <Button variant="danger" size="sm" onClick={() => handleSelectBid(selectedAuction.auction.id, undefined, true)}>
                  {t('rejectAll')}
                </Button>
              </div>
            )}
          </div>
        )}
      </Modal>

      {/* Deal token preview modal */}
      <Modal open={Boolean(tokenModal)} onClose={() => setTokenModal(null)} title={`Deal Token ${tokenModal?.deal_token_code || ''}`}>
        {tokenModal && (
          <div className="space-y-4 text-sm">
            <div className="rounded-xl bg-amber-50 p-3 text-xs text-amber-900 dark:bg-amber-950/40 dark:text-amber-200">{tokenModal.disclaimer}</div>
            <div className="flex justify-center">
              <img src={tokenModal.qr_data_url} alt="Deal token QR" className="h-36 w-36 rounded-xl border p-1 bg-white" />
            </div>
            <dl className="space-y-1.5 text-xs">
              <div className="flex justify-between"><dt className="text-slate-500">Buyer</dt><dd className="font-bold">{tokenModal.buyer.business_name}</dd></div>
              <div className="flex justify-between"><dt className="text-slate-500">Quantity</dt><dd className="font-bold">{formatKg(tokenModal.produce.confirmed_quantity_kg)}</dd></div>
              <div className="flex justify-between"><dt className="text-slate-500">Net Earnings</dt><dd className="font-extrabold text-forest">{formatINR(tokenModal.financials.expected_net_amount)}</dd></div>
            </dl>
            <Button className="w-full" onClick={() => downloadPdfWithAuth(`/api/deals/${tokenModal.deal_id}/token.pdf`, `${tokenModal.deal_token_code}.pdf`)}>
              <Download className="h-4 w-4" /> {t('downloadPdf')}
            </Button>
          </div>
        )}
      </Modal>
    </DashboardLayout>
  );
};
