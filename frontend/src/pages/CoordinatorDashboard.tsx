import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Camera,
  Check,
  CheckCircle2,
  ClipboardCheck,
  ClipboardList,
  Gavel,
  Layers,
  LayoutDashboard,
  Mic,
  PhoneCall,
  Plus,
  Send,
  Sparkles,
  Sprout,
  UserPlus,
  Users,
  X,
} from 'lucide-react';
import { DashboardLayout, NavItem } from '../layouts/DashboardLayout';
import { CallRequestsPanel } from '../components/CallRequestsPanel';
import { RythuBotCharacter } from '../components/RythuBot';
import { AgriculturalIllustration } from '../components/AgriculturalIllustration';
import { openPrivateDocument, VerificationBadge } from '../components/VerificationBadge';
import { Button, Card, EmptyState, Modal, SkeletonRow, StatCard, StatusBadge } from '../components/UI';
import { useApp } from '../contexts/AppContext';
import { apiFetch, formatINR, formatKg, getToken } from '../services/api';
import { CropLot, Deal } from '../types';

export const CoordinatorDashboard: React.FC = () => {
  const { user, lang, pushToast, lastWsEvent, wsReconnectCount } = useApp();
  const isTe = lang === 'te';
  const [tab, setTab] = useState('overview');
  const [farmers, setFarmers] = useState<any[]>([]);
  const [memberships, setMemberships] = useState<any[]>([]);
  const [verifications, setVerifications] = useState<{ counts: any; applications: any[] }>({ counts: {}, applications: [] });
  const [verReview, setVerReview] = useState<{ id: string; reason: string; notes: string; docs: boolean; farming: boolean; member: boolean; field: boolean; fieldNotes: string }>({
    id: '',
    reason: '',
    notes: '',
    docs: true,
    farming: true,
    member: true,
    field: false,
    fieldNotes: '',
  });
  const [inventory, setInventory] = useState<any>(null);
  const [fpoAuctions, setFpoAuctions] = useState<any[]>([]);
  const [lots, setLots] = useState<CropLot[]>([]);
  const [pools, setPools] = useState<any[]>([]);
  const [deals, setDeals] = useState<Deal[]>([]);
  const [loading, setLoading] = useState(true);

  // Assisted field farmer registration (for farmers without smartphones)
  const [newFarmer, setNewFarmer] = useState({
    full_name: '',
    phone: '',
    village: 'Tenali',
    district: user?.coordinator?.district || 'Guntur',
    land_area_acres: '3.5',
    preferred_language: 'te',
    consent_granted: true,
    consent_note: 'Verbal consent recorded in field visit',
  });

  // Create crop lot for an assigned farmer
  const [createLotOpen, setCreateLotOpen] = useState(false);
  const [lotForm, setLotForm] = useState({
    farmer_id: '',
    crop_slug: 'chilli',
    variety_name: 'Teja (S17)',
    input_quantity: '100',
    input_unit: 'kg' as 'kg' | 'quintal' | 'tonne',
    village: '',
    district: user?.coordinator?.district || 'Guntur',
    pickup_location: '',
    declared_quality: 'Grade A',
    dryness_status: 'Sun-dried',
    expected_price_per_kg: '165',
  });

  // Collective selling pool creation
  const [poolTitle, setPoolTitle] = useState('');
  const [poolExpectedPrice, setPoolExpectedPrice] = useState('');
  const [selectedPoolLotIds, setSelectedPoolLotIds] = useState<string[]>([]);

  // Buyer matching & send proposal modal
  const [matchLotId, setMatchLotId] = useState<string | null>(null);
  const [matchData, setMatchData] = useState<any>(null);
  const [sendingProposal, setSendingProposal] = useState(false);

  // Physical quality inspection modal
  const [inspectDeal, setInspectDeal] = useState<Deal | null>(null);
  const [insForm, setInsForm] = useState({
    result: 'accepted',
    measured_moisture_pct: '10.5',
    dryness_rating: 'Good',
    notes: '',
  });

  const loadAll = useCallback(async () => {
    try {
      const [f, mem, ver, inv, auc, l, p, d] = await Promise.all([
        apiFetch('/api/farmers'),
        apiFetch('/api/fpo/memberships').catch(() => ({ memberships: [] })),
        apiFetch('/api/fpo/verifications').catch(() => ({ counts: {}, applications: [] })),
        apiFetch('/api/fpo/inventory').catch(() => null),
        apiFetch('/api/fpo/auctions').catch(() => ({ auctions: [] })),
        apiFetch('/api/lots'),
        apiFetch('/api/fpo/pools').catch(() => ({ pools: [] })),
        apiFetch('/api/deals'),
      ]);
      setFarmers(f);
      setMemberships(mem.memberships || []);
      setVerifications(ver || { counts: {}, applications: [] });
      setInventory(inv);
      setFpoAuctions(auc.auctions || []);
      setLots(l);
      setPools(p.pools || []);
      setDeals(d);
    } catch (e: any) {
      pushToast(e.message || 'Failed loading coordinator data', 'error');
    } finally {
      setLoading(false);
    }
  }, [pushToast]);

  const respondMembership = async (id: string, action: 'approve' | 'reject') => {
    try {
      await apiFetch(`/api/fpo/memberships/${id}/respond`, {
        method: 'POST',
        body: JSON.stringify({ action }),
      });
      pushToast(`Membership request ${action}d.`, 'success');
      await loadAll();
    } catch (err: any) {
      pushToast(err.message || `Could not ${action} membership`, 'error');
    }
  };

  const reviewFarmerApp = async (reqId: string, action: 'under_review' | 'request_info' | 'approve' | 'reject') => {
    const useForm = verReview.id === reqId;
    const reason = useForm ? verReview.reason.trim() : '';
    if ((action === 'reject' || action === 'request_info') && !reason) {
      pushToast('Enter a clear reason in the Reason box before rejecting or requesting more info.', 'error');
      setVerReview((prev) => ({ ...prev, id: reqId }));
      return;
    }
    try {
      await apiFetch(`/api/fpo/verifications/${reqId}/review`, {
        method: 'POST',
        body: JSON.stringify({
          action,
          documents_reviewed: useForm ? verReview.docs : action === 'approve',
          farming_activity_confirmed: useForm ? verReview.farming : action === 'approve',
          fpo_membership_confirmed: useForm ? verReview.member : action === 'approve',
          field_verification_performed: useForm ? verReview.field : false,
          field_verification_findings: useForm ? verReview.fieldNotes : '',
          reason,
          notes: useForm ? verReview.notes : '',
        }),
      });
      pushToast(`Farmer verification marked ${action.replace('_', ' ')}!`, 'success');
      setVerReview({ id: '', reason: '', notes: '', docs: true, farming: true, member: true, field: false, fieldNotes: '' });
      await loadAll();
    } catch (err: any) {
      pushToast(err.message || 'Verification review failed', 'error');
    }
  };

  const requestFpoCall = async (auc: any, bid: any) => {
    try {
      const res = await apiFetch('/api/call-requests', {
        method: 'POST',
        body: JSON.stringify({
          auction_id: auc.id,
          lot_id: auc.lot_id,
          bid_id: bid.bid_id,
          buyer_id: bid.buyer_id,
          fpo_id: user?.coordinator?.id,
          initiated_by_role: 'fpo',
          note: `${user?.coordinator?.fpo_name || 'FPO'} requested a 3-way AI broker negotiation call.`,
        }),
      });
      pushToast(`3-Way call request ${res.call_request.request_code} sent to ${bid.buyer_name}!`, 'success');
      await loadAll();
    } catch (err: any) {
      pushToast(err.message || 'Could not send call request', 'error');
    }
  };

  useEffect(() => {
    loadAll();
  }, [loadAll, lastWsEvent?.ts, wsReconnectCount]);

  const registerFarmer = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await apiFetch('/api/farmers', {
        method: 'POST',
        body: JSON.stringify({ ...newFarmer, land_area_acres: Number(newFarmer.land_area_acres || 1) }),
      });
      pushToast('Field farmer registered with recorded consent!', 'success');
      setNewFarmer({ ...newFarmer, full_name: '', phone: '' });
      await loadAll();
      setTab('farmers');
    } catch (err: any) {
      pushToast(err.message, 'error');
    }
  };

  const handleCreateLot = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!lotForm.farmer_id) {
      pushToast('Select an assigned farmer first.', 'error');
      return;
    }
    try {
      const created = await apiFetch<CropLot>('/api/lots', {
        method: 'POST',
        body: JSON.stringify({
          farmer_id: lotForm.farmer_id,
          crop_slug: lotForm.crop_slug,
          variety_name: lotForm.variety_name,
          input_quantity: Number(lotForm.input_quantity),
          input_unit: lotForm.input_unit,
          village: lotForm.village || 'Village',
          district: lotForm.district || 'Guntur',
          pickup_location: lotForm.pickup_location || `${lotForm.village}, ${lotForm.district}`,
          declared_quality: lotForm.declared_quality,
          dryness_status: lotForm.dryness_status,
          expected_price_per_kg: lotForm.expected_price_per_kg ? Number(lotForm.expected_price_per_kg) : null,
        }),
      });
      await apiFetch(`/api/lots/${created.id}/confirm`, { method: 'POST' });
      pushToast(`Crop lot created & confirmed (${formatKg(created.quantity_kg)} ${created.variety_name})!`, 'success');
      setCreateLotOpen(false);
      await loadAll();
    } catch (err: any) {
      pushToast(err.message || 'Could not create crop lot', 'error');
    }
  };

  const handlePhotoUpload = async (lotId: string, file: File) => {
    const fd = new FormData();
    fd.append('file', file);
    const token = getToken();
    try {
      const resp = await fetch(`/api/lots/${lotId}/images?caption=${encodeURIComponent('FPO field photo evidence')}`, {
        method: 'POST',
        headers: token ? { Authorization: `Bearer ${token}` } : {},
        body: fd,
      });
      const data = await resp.json();
      if (!resp.ok) throw new Error(data.detail || 'Upload failed');
      pushToast('Crop photo uploaded as quality evidence!', 'success');
      await loadAll();
    } catch (err: any) {
      pushToast(err.message || 'Photo upload failed', 'error');
    }
  };

  const togglePoolLot = (lotId: string) => {
    setSelectedPoolLotIds((prev) =>
      prev.includes(lotId) ? prev.filter((id) => id !== lotId) : [...prev, lotId]
    );
  };

  const handleCreatePool = async (e: React.FormEvent) => {
    e.preventDefault();
    if (selectedPoolLotIds.length < 2) {
      pushToast('Select at least 2 same-crop lots to create a collective pool.', 'error');
      return;
    }
    try {
      const pool = await apiFetch('/api/fpo/pools', {
        method: 'POST',
        body: JSON.stringify({
          title: poolTitle.trim() || `${user?.coordinator?.fpo_name || 'FPO'} Bulk Lot`,
          lot_ids: selectedPoolLotIds,
          expected_price_per_kg: poolExpectedPrice ? Number(poolExpectedPrice) : undefined,
        }),
      });
      pushToast(`Collective Pool ${pool.pool_code} created (${formatKg(pool.total_quantity_kg)})!`, 'success');
      setPoolTitle('');
      setPoolExpectedPrice('');
      setSelectedPoolLotIds([]);
      await loadAll();
    } catch (err: any) {
      pushToast(err.message || 'Could not create collective pool', 'error');
    }
  };

  const openMatchModal = async (lotId: string) => {
    setMatchLotId(lotId);
    setMatchData(null);
    try {
      const res = await apiFetch(`/api/lots/${lotId}/recommendations`);
      setMatchData(res);
    } catch (err: any) {
      pushToast(err.message || 'Could not fetch matching buyers', 'error');
      setMatchLotId(null);
    }
  };

  const sendProposal = async (lotId: string, buyerIds: string[]) => {
    setSendingProposal(true);
    try {
      const res = await apiFetch('/api/proposals', {
        method: 'POST',
        body: JSON.stringify({ lot_id: lotId, buyer_ids: buyerIds, message: `Proposal submitted by ${user?.coordinator?.fpo_name || 'FPO Coordinator'}` }),
      });
      pushToast(`Proposal sent to ${res.sent_count} registered buyer(s) — Auction ${res.auction_code}!`, 'success');
      setMatchLotId(null);
      await loadAll();
    } catch (err: any) {
      pushToast(err.message || 'Failed sending proposal', 'error');
    } finally {
      setSendingProposal(false);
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
          notes: insForm.notes || 'Recorded by FPO Field Coordinator',
        }),
      });
      pushToast('Physical quality inspection recorded!', 'success');
      setInspectDeal(null);
      await loadAll();
    } catch (err: any) {
      pushToast(err.message || 'Inspection update failed', 'error');
    }
  };

  const poolableLots = lots.filter((l) => !['sold', 'reserved', 'pooled'].includes(l.status));

  const pendingMemberships = memberships.filter((m) => m.status === 'pending');
  const pendingVerifications = Number(verifications.counts?.pending || 0) + Number(verifications.counts?.under_review || 0);

  const navItems: NavItem[] = [
    { id: 'overview', label: isTe ? 'అవలోకనం' : 'Overview', icon: <LayoutDashboard className="h-4 w-4" /> },
    { id: 'verifications', label: isTe ? 'రైతు ధృవీకరణ' : 'Farmer Verification', icon: <CheckCircle2 className="h-4 w-4" />, badge: pendingVerifications },
    { id: 'farmers', label: isTe ? 'సభ్య రైతులు' : 'Assigned Farmers', icon: <Users className="h-4 w-4" />, badge: farmers.length + pendingMemberships.length },
    { id: 'register', label: isTe ? 'రైతును చేర్చండి' : 'Add Field Farmer', icon: <UserPlus className="h-4 w-4" /> },
    { id: 'inventory', label: isTe ? 'ఉమ్మడి నిల్వలు' : 'Collective Inventory', icon: <Sprout className="h-4 w-4" />, badge: inventory?.by_crop_variety?.length || 0 },
    { id: 'lots', label: isTe ? 'పంట లిస్టింగ్స్' : 'Assisted Listings', icon: <Sprout className="h-4 w-4" />, badge: lots.length },
    { id: 'pools', label: isTe ? 'ఉమ్మడి విక్రయం' : 'Collective Selling', icon: <Layers className="h-4 w-4" />, badge: pools.length },
    { id: 'bids', label: isTe ? 'వచ్చిన బిడ్లు' : 'Received Bids', icon: <Gavel className="h-4 w-4" />, badge: fpoAuctions.reduce((s, a) => s + (a.bids_count || 0), 0) },
    { id: 'deals', label: isTe ? 'లావాదేవీలు' : 'Transactions', icon: <ClipboardList className="h-4 w-4" />, badge: deals.length },
  ];

  return (
    <DashboardLayout
      title={user?.coordinator?.fpo_name || (isTe ? 'FPO అధికారి పోర్టల్' : 'FPO Coordinator Portal')}
      subtitle={isTe ? 'రైతులను కలపండి, బల్క్ లాట్లు సిద్ధం చేయండి & ఒప్పందాలను ట్రాక్ చేయండి' : 'Connect farmers, aggregate bulk lots, upload field photos & track deals'}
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
              <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
                <StatCard label={isTe ? 'సభ్య రైతులు' : 'Assigned Farmers'} value={farmers.length} icon={<Users className="h-5 w-5" />} />
                <StatCard label={isTe ? 'పంట లాట్లు' : 'Assisted Lots'} value={lots.length} icon={<Sprout className="h-5 w-5" />} accent="amber" />
                <StatCard label={isTe ? 'ఉమ్మడి పూల్స్' : 'Collective Pools'} value={pools.length} icon={<Layers className="h-5 w-5" />} />
                <StatCard label={isTe ? 'ఒప్పందాలు' : 'Tracked Deals'} value={deals.length} icon={<ClipboardList className="h-5 w-5" />} />
              </div>

              <div className="grid gap-4 md:grid-cols-2">
                <Card>
                  <h2 className="text-base font-extrabold">FPO Officer Workflow</h2>
                  <ol className="mt-3 space-y-2 text-xs text-slate-600 dark:text-slate-300">
                    <li><strong>1. Connected Farmers:</strong> Self-registered <em>Under FPO</em> farmers appear automatically in <strong>Assigned Farmers</strong>. Add village farmers without smartphones in <strong>Add Field Farmer</strong>.</li>
                    <li><strong>2. Create &amp; Verify Lots:</strong> List crop details &amp; upload field photos in <strong>Assisted Listings</strong>.</li>
                    <li><strong>3. Collective Bulk Selling:</strong> Combine 2+ same-crop lots into one bulk lot in <strong>Collective Selling</strong> — each farmer&apos;s exact share % and payout split are calculated automatically.</li>
                    <li><strong>4. Match Buyers &amp; Track Deals:</strong> Send proposals to registered buyers and record physical inspections under <strong>Transactions</strong>.</li>
                  </ol>
                </Card>

                <Card className="flex flex-col justify-between border-2 border-[#E88B59] bg-[#FDEEE5]/70">
                  <div className="flex items-start justify-between gap-3">
                    <div className="flex items-start gap-3">
                      <RythuBotCharacter state="greeting" variant="fpo" size="sm" className="shrink-0" />
                      <div>
                        <span className="inline-flex rounded-full bg-[#E88B59] px-2.5 py-0.5 text-[10px] font-extrabold uppercase tracking-wider text-white">
                          {isTe ? 'FPO రైతుసారథి' : 'FPO RythuSaarathi'}
                        </span>
                        <h2 className="mt-1 font-display text-xl font-bold text-[#283B2A]">
                          {isTe ? 'మీ రైతులను సమన్వయం చేయండి' : 'Coordinate Your Farmers'}
                        </h2>
                        <p className="mt-1 text-xs font-semibold text-[#5F705D]">
                          {isTe ? 'మంచి బల్క్ ధరల కోసం అనుమతించిన పంటలను సమీకరించి ధృవీకరించబడిన కొనుగోలుదారులను కలవండి.' : 'Pool authorised harvests for stronger bulk prices & connect with verified buyers.'}
                        </p>
                      </div>
                    </div>
                    <AgriculturalIllustration name="warehouse" className="hidden h-14 w-16 shrink-0 sm:block" />
                  </div>
                  <div className="mt-4 flex flex-wrap gap-2">
                    <Link to="/voice?role=fpo">
                      <Button variant="purple" size="sm">
                        <Mic className="h-4 w-4" /> {isTe ? 'FPO రైతుసారథి వాయిస్' : 'FPO RythuSaarathi Voice'}
                      </Button>
                    </Link>
                    <Button variant="outline" size="sm" onClick={() => { setTab('lots'); setCreateLotOpen(true); }} disabled={farmers.length === 0}>
                      <Plus className="h-4 w-4" /> {isTe ? 'పంట లాట్ సృష్టించండి' : 'Create Crop Lot'}
                    </Button>
                    <Button variant="outline" size="sm" onClick={() => setTab('pools')}>
                      <Layers className="h-4 w-4" /> {isTe ? 'బల్క్ పూల్ చేయండి' : 'Pool Bulk Lots'}
                    </Button>
                  </div>
                </Card>
              </div>

              <CallRequestsPanel role="fpo" title="FPO ↔ Buyer 3-Way Call Requests" />
            </div>
          )}

          {tab === 'verifications' && (
            <div className="space-y-4">
              <div className="grid gap-3 sm:grid-cols-3 lg:grid-cols-6">
                <StatCard label="Total" value={verifications.counts?.total || 0} icon={<Users className="h-4 w-4" />} />
                <StatCard label="Pending" value={verifications.counts?.pending || 0} icon={<ClipboardList className="h-4 w-4" />} accent="amber" />
                <StatCard label="Under Review" value={verifications.counts?.under_review || 0} icon={<ClipboardCheck className="h-4 w-4" />} />
                <StatCard label="Info Needed" value={verifications.counts?.additional_info || 0} icon={<ClipboardCheck className="h-4 w-4" />} />
                <StatCard label="Verified" value={verifications.counts?.verified || 0} icon={<CheckCircle2 className="h-4 w-4" />} />
                <StatCard label="Rejected" value={verifications.counts?.rejected || 0} icon={<X className="h-4 w-4" />} />
              </div>

              {(verifications.applications || []).length === 0 ? (
                <EmptyState icon={<CheckCircle2 className="h-6 w-6" />} title="No farmer verification applications yet" description="When farmers register under your FPO, their applications arrive here automatically." />
              ) : (
                (verifications.applications || []).map((app: any) => (
                  <Card key={app.id} className="space-y-3">
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div>
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="font-mono text-xs font-bold text-forest">{app.request_code}</span>
                          <VerificationBadge status={app.status} role="farmer" />
                          {app.is_demo_application && <span className="rounded-full bg-purple-100 px-2 py-0.5 text-[10px] font-bold text-purple-800">DEMO</span>}
                        </div>
                        <h3 className="mt-1 text-base font-extrabold">{app.farmer_name}</h3>
                        <p className="text-xs text-slate-500">
                          {app.village}{app.mandal ? `, ${app.mandal}` : ''}, {app.district} • Phone: {app.farmer_phone || '—'} • Category: <strong>{String(app.farmer_category).replace(/_/g, ' ')}</strong>
                        </p>
                        <p className="text-xs text-slate-600 dark:text-slate-300">
                          Crops: <strong>{(app.crops_cultivated || []).join(', ') || 'Not specified'}</strong> • Area: <strong>{app.cultivated_area_acres ?? '—'} acres</strong>
                        </p>
                      </div>
                      <span className="text-[11px] text-slate-500">{app.submitted_at ? new Date(app.submitted_at).toLocaleDateString() : ''}</span>
                    </div>

                    {(app.documents || []).length > 0 && (
                      <div className="flex flex-wrap gap-2 text-xs">
                        {app.documents.map((d: any) => (
                          <button
                            key={d.id}
                            type="button"
                            onClick={() => openPrivateDocument(d.id, d.original_filename).catch((e) => pushToast(e.message, 'error'))}
                            className="inline-flex items-center gap-1 rounded-lg border border-sage-light bg-canvas px-2.5 py-1 font-semibold hover:border-forest dark:bg-[#0e1714]"
                          >
                            Review {d.document_type} {d.is_demo_document ? '[DEMO]' : ''}
                          </button>
                        ))}
                      </div>
                    )}

                    {app.decision_reason && (
                      <p className="rounded-lg bg-canvas px-3 py-1.5 text-xs text-slate-600 dark:bg-[#0e1714]">
                        <strong>Decision / Feedback:</strong> {app.decision_reason}
                      </p>
                    )}

                    {app.status !== 'VERIFIED' && (
                      <div className="space-y-2 border-t border-sage-light/60 pt-3 text-xs">
                        <div className="flex flex-wrap gap-3">
                          <label className="flex items-center gap-1.5">
                            <input type="checkbox" checked={verReview.id === app.id ? verReview.docs : true} onChange={(e) => setVerReview({ ...verReview, id: app.id, docs: e.target.checked })} className="accent-forest" />
                            Docs Reviewed
                          </label>
                          <label className="flex items-center gap-1.5">
                            <input type="checkbox" checked={verReview.id === app.id ? verReview.farming : true} onChange={(e) => setVerReview({ ...verReview, id: app.id, farming: e.target.checked })} className="accent-forest" />
                            Farming Activity Confirmed
                          </label>
                          <label className="flex items-center gap-1.5">
                            <input type="checkbox" checked={verReview.id === app.id ? verReview.member : true} onChange={(e) => setVerReview({ ...verReview, id: app.id, member: e.target.checked })} className="accent-forest" />
                            FPO Member Confirmed
                          </label>
                          <label className="flex items-center gap-1.5">
                            <input type="checkbox" checked={verReview.id === app.id ? verReview.field : false} onChange={(e) => setVerReview({ ...verReview, id: app.id, field: e.target.checked })} className="accent-forest" />
                            Physical Field Check Done
                          </label>
                        </div>
                        <div className="grid gap-2 sm:grid-cols-2">
                          <input
                            placeholder="Reason (required for Reject / Request Info)"
                            value={verReview.id === app.id ? verReview.reason : ''}
                            onChange={(e) => setVerReview({ ...verReview, id: app.id, reason: e.target.value })}
                            className="rounded-lg border border-sage-light px-2.5 py-1.5 dark:bg-[#0e1714]"
                          />
                          <input
                            placeholder="Officer review notes (optional)"
                            value={verReview.id === app.id ? verReview.notes : ''}
                            onChange={(e) => setVerReview({ ...verReview, id: app.id, notes: e.target.value })}
                            className="rounded-lg border border-sage-light px-2.5 py-1.5 dark:bg-[#0e1714]"
                          />
                        </div>
                        <div className="flex flex-wrap gap-2">
                          <Button size="sm" onClick={() => reviewFarmerApp(app.id, 'approve')}>
                            <Check className="h-3.5 w-3.5" /> Approve Farmer
                          </Button>
                          <Button size="sm" variant="outline" onClick={() => reviewFarmerApp(app.id, 'under_review')}>
                            Mark Under Review
                          </Button>
                          <Button size="sm" variant="secondary" onClick={() => reviewFarmerApp(app.id, 'request_info')}>
                            Request Additional Info
                          </Button>
                          <Button size="sm" variant="danger" onClick={() => reviewFarmerApp(app.id, 'reject')}>
                            <X className="h-3.5 w-3.5" /> Reject Farmer
                          </Button>
                        </div>
                      </div>
                    )}
                  </Card>
                ))
              )}
            </div>
          )}

          {tab === 'farmers' && (
            <div className="space-y-4">
              {pendingMemberships.length > 0 && (
                <Card className="border-amber-200 bg-amber-50/40 dark:border-amber-800 dark:bg-amber-950/20">
                  <h2 className="text-sm font-extrabold">Pending Farmer Membership Requests ({pendingMemberships.length})</h2>
                  <div className="mt-3 space-y-2 text-xs">
                    {pendingMemberships.map((m) => (
                      <div key={m.id} className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-amber-200 bg-white p-3 dark:border-amber-900 dark:bg-[#0e1714]">
                        <div>
                          <p className="font-bold">{m.farmer_name} — {m.farmer_village}, {m.farmer_district}</p>
                          <p className="text-[11px] text-slate-500">{m.authorisation_note || 'Requested to join your FPO'}</p>
                        </div>
                        <div className="flex gap-2">
                          <Button size="sm" onClick={() => respondMembership(m.id, 'approve')}>
                            <Check className="h-3.5 w-3.5" /> Approve
                          </Button>
                          <Button size="sm" variant="danger" onClick={() => respondMembership(m.id, 'reject')}>
                            <X className="h-3.5 w-3.5" /> Reject
                          </Button>
                        </div>
                      </div>
                    ))}
                  </div>
                </Card>
              )}
              <p className="text-xs text-slate-500">
                Farmers who registered with <strong>Under FPO</strong> at signup appear here automatically — no need to register them twice.
              </p>
              <Card className="overflow-x-auto p-0">
                <table className="w-full min-w-[560px] text-left text-sm">
                  <thead className="border-b border-sage-light bg-canvas text-xs uppercase text-slate-500 dark:border-emerald-900 dark:bg-[#0e1714]">
                    <tr><th className="px-4 py-3">Name</th><th className="px-4 py-3">Phone</th><th className="px-4 py-3">Location</th><th className="px-4 py-3">Consent</th><th className="px-4 py-3">Action</th></tr>
                  </thead>
                  <tbody>
                    {farmers.length === 0 ? (
                      <tr><td colSpan={5} className="px-4 py-8 text-center text-slate-500">No farmers linked to this FPO yet.</td></tr>
                    ) : (
                      farmers.map((f) => (
                        <tr key={f.id} className="border-b border-sage-light/40 last:border-0 dark:border-emerald-900/40">
                          <td className="px-4 py-3 font-bold">{f.full_name}</td>
                          <td className="px-4 py-3">{f.phone}</td>
                          <td className="px-4 py-3">{f.village}, {f.district}</td>
                          <td className="px-4 py-3"><StatusBadge status={f.consent_status ? 'CONFIRMED' : 'PENDING'} /></td>
                          <td className="px-4 py-3">
                            <Button
                              size="sm"
                              variant="outline"
                              onClick={() => {
                                setLotForm({ ...lotForm, farmer_id: f.id, village: f.village, district: f.district, pickup_location: `${f.village}, ${f.district}` });
                                setCreateLotOpen(true);
                              }}
                            >
                              + List Crop
                            </Button>
                          </td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </Card>
            </div>
          )}

          {tab === 'register' && (
            <Card className="max-w-xl">
              <h2 className="text-lg font-extrabold">Add Field Farmer (No Smartphone / With Consent)</h2>
              <p className="mt-1 text-xs text-slate-500">
                Use this only for village farmers without app access. Farmers who already registered under your FPO at <code>/register</code> appear automatically in <strong>Assigned Farmers</strong>.
              </p>
              <form onSubmit={registerFarmer} className="mt-4 space-y-3 text-sm">
                <input required placeholder="Farmer Full Name" value={newFarmer.full_name} onChange={(e) => setNewFarmer({ ...newFarmer, full_name: e.target.value })} className="w-full rounded-xl border border-sage-light px-3 py-2 dark:border-emerald-800 dark:bg-[#0e1714]" />
                <input required placeholder="Phone Number" value={newFarmer.phone} onChange={(e) => setNewFarmer({ ...newFarmer, phone: e.target.value })} className="w-full rounded-xl border border-sage-light px-3 py-2 dark:border-emerald-800 dark:bg-[#0e1714]" />
                <div className="grid grid-cols-2 gap-3">
                  <input required placeholder="Village" value={newFarmer.village} onChange={(e) => setNewFarmer({ ...newFarmer, village: e.target.value })} className="w-full rounded-xl border border-sage-light px-3 py-2 dark:border-emerald-800 dark:bg-[#0e1714]" />
                  <input required placeholder="District" value={newFarmer.district} onChange={(e) => setNewFarmer({ ...newFarmer, district: e.target.value })} className="w-full rounded-xl border border-sage-light px-3 py-2 dark:border-emerald-800 dark:bg-[#0e1714]" />
                </div>
                <label className="flex items-start gap-2 text-xs text-slate-600 dark:text-slate-300">
                  <input type="checkbox" required checked={newFarmer.consent_granted} onChange={(e) => setNewFarmer({ ...newFarmer, consent_granted: e.target.checked })} className="mt-0.5 accent-forest" />
                  <span>Confirmed that the farmer gave informed consent for RythuSaarathi AI registration and Telugu voice calls.</span>
                </label>
                <Button type="submit" className="w-full">Register Field Farmer</Button>
              </form>
            </Card>
          )}

          {tab === 'inventory' && (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h2 className="text-base font-extrabold">Dynamic Collective Crop Inventory</h2>
                  <p className="text-xs text-slate-500">Computed dynamically from farmer-authorised contributions (zero hardcoded totals).</p>
                </div>
                <Link to="/voice?role=fpo">
                  <Button size="sm"><Mic className="h-3.5 w-3.5" /> Ask FPO AI About Inventory</Button>
                </Link>
              </div>
              <div className="grid gap-4 sm:grid-cols-4">
                <StatCard label="Authorised Total" value={formatKg(inventory?.total_authorised_kg || 0)} icon={<Layers className="h-5 w-5" />} />
                <StatCard label="Available" value={formatKg(inventory?.total_available_kg || 0)} icon={<Sprout className="h-5 w-5" />} />
                <StatCard label="Reserved / Pooled" value={formatKg(inventory?.total_reserved_kg || 0)} icon={<ClipboardList className="h-5 w-5" />} accent="amber" />
                <StatCard label="Sold" value={formatKg(inventory?.total_sold_kg || 0)} icon={<CheckCircle2 className="h-5 w-5" />} />
              </div>
              {!(inventory?.by_crop_variety?.length) ? (
                <EmptyState icon={<Sprout className="h-6 w-6" />} title="No authorised farmer contributions yet" description="When approved member farmers authorise produce through their Farmer AI Voice Agent, it aggregates here by crop and variety." />
              ) : (
                <div className="space-y-3">
                  {inventory.by_crop_variety.map((g: any, idx: number) => (
                    <Card key={idx} className="space-y-3">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div>
                          <h3 className="text-base font-extrabold">{g.crop_name} — {g.variety_name}</h3>
                          <p className="text-xs text-slate-500">
                            {g.contributing_farmers_count} contributing farmer(s) • Available: <strong>{formatKg(g.available_kg)}</strong> • Reserved: <strong>{formatKg(g.reserved_kg)}</strong> • Sold: <strong>{formatKg(g.sold_kg)}</strong>
                            {g.min_acceptable_price_per_kg ? ` • Min floor: ${formatINR(g.min_acceptable_price_per_kg)}/kg` : ''}
                          </p>
                        </div>
                        <span className="rounded-full bg-forest/10 px-3 py-1 text-xs font-extrabold text-forest tabular-nums">
                          {formatKg(g.total_authorised_kg)}
                        </span>
                      </div>
                      <div className="overflow-x-auto">
                        <table className="w-full min-w-[520px] text-left text-xs">
                          <thead className="border-b border-sage-light text-slate-500">
                            <tr><th className="py-1.5">Code</th><th className="py-1.5">Farmer</th><th className="py-1.5">Authorised</th><th className="py-1.5">Available</th><th className="py-1.5">Min ₹/kg</th><th className="py-1.5">Status</th></tr>
                          </thead>
                          <tbody>
                            {(g.contributions || []).map((c: any) => (
                              <tr key={c.id} className="border-b border-sage-light/40 last:border-0">
                                <td className="py-1.5 font-mono text-[11px]">{c.contribution_code}</td>
                                <td className="py-1.5 font-bold">{c.farmer_name} ({c.farmer_village})</td>
                                <td className="py-1.5 tabular-nums">{formatKg(c.authorised_qty_kg)}</td>
                                <td className="py-1.5 tabular-nums">{formatKg(c.available_qty_kg)}</td>
                                <td className="py-1.5 tabular-nums">{c.min_price_per_kg ? formatINR(c.min_price_per_kg) : '—'}</td>
                                <td className="py-1.5"><StatusBadge status={c.status} /></td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </Card>
                  ))}
                </div>
              )}
            </div>
          )}

          {tab === 'bids' && (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-base font-extrabold">FPO Collective Auctions &amp; Ranked Buyer Bids</h2>
                <Button size="sm" variant="outline" onClick={loadAll}>Refresh</Button>
              </div>
              {fpoAuctions.length === 0 ? (
                <EmptyState icon={<Gavel className="h-6 w-6" />} title="No FPO collective auctions yet" description="Create a collective pool and send proposals to registered buyers to receive competing bids." />
              ) : (
                fpoAuctions.map((auc) => (
                  <Card key={auc.id} className="space-y-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <span className="font-mono text-xs font-bold text-forest">{auc.auction_code}</span>
                        <h3 className="text-base font-extrabold">{auc.crop_name} — {auc.variety_name} ({formatKg(auc.quantity_kg)})</h3>
                        <p className="text-xs text-slate-500">{auc.participants_count} invited buyer(s) • {auc.bids_count} active bid(s)</p>
                      </div>
                      <StatusBadge status={auc.status} />
                    </div>
                    {auc.rankings?.length === 0 ? (
                      <p className="text-xs text-slate-500">Waiting for buyer bids...</p>
                    ) : (
                      <div className="space-y-2">
                        {auc.rankings.map((b: any) => (
                          <div key={b.bid_id} className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-sage-light/70 bg-canvas p-3 text-xs dark:border-emerald-900 dark:bg-[#0e1714]">
                            <div>
                              <p className="font-bold">#{b.rank} {b.buyer_name} ({b.buyer_city})</p>
                              <p className="text-slate-500">
                                Offered: <strong>{formatINR(b.offered_price_per_kg)}/kg</strong> • Qty: {formatKg(b.quantity_kg)} • Gross: {formatINR(b.gross_amount)} • Transport: −{formatINR(b.transport_deduction)} • <strong className="text-forest">Net: {formatINR(b.net_amount)}</strong>
                              </p>
                            </div>
                            <Button size="sm" onClick={() => requestFpoCall(auc, b)}>
                              <PhoneCall className="h-3.5 w-3.5" /> Request 3-Way Call
                            </Button>
                          </div>
                        ))}
                      </div>
                    )}
                  </Card>
                ))
              )}
            </div>
          )}

          {tab === 'lots' && (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-base font-extrabold">Assisted Crop Listings</h2>
                <Button
                  size="sm"
                  disabled={farmers.length === 0}
                  onClick={() => {
                    const first = farmers[0];
                    if (first) setLotForm({ ...lotForm, farmer_id: first.id, village: first.village, district: first.district, pickup_location: `${first.village}, ${first.district}` });
                    setCreateLotOpen(true);
                  }}
                >
                  <Plus className="h-4 w-4" /> Create Crop Lot for Farmer
                </Button>
              </div>
              {lots.length === 0 ? (
                <EmptyState icon={<Sprout className="h-6 w-6" />} title="No assisted crop lots yet" description="Create a crop listing for any assigned farmer (or wait for them to list via Voice Studio)." />
              ) : (
                <div className="grid gap-4 md:grid-cols-2">
                  {lots.map((l) => (
                    <Card key={l.id} className="space-y-3">
                      <div className="flex justify-between gap-2">
                        <div>
                          <h3 className="font-bold">{l.crop_name_en} — {l.variety_name}</h3>
                          <p className="text-xs text-slate-500">{l.farmer_name} • {l.village}, {l.district}</p>
                        </div>
                        <StatusBadge status={l.status} />
                      </div>
                      <p className="text-xs">
                        Qty: <strong>{formatKg(l.quantity_kg)}</strong> • Expected: <strong>{l.expected_price_per_kg ? `${formatINR(l.expected_price_per_kg)}/kg` : 'Open'}</strong> • Quality: {l.declared_quality}
                      </p>
                      {l.images?.length > 0 && (
                        <div className="flex flex-wrap gap-2">
                          {l.images.map((img) => (
                            <img key={img.id} src={img.file_url} alt={img.caption || 'Crop evidence'} className="h-14 w-14 rounded-lg border object-cover" />
                          ))}
                        </div>
                      )}
                      <div className="flex flex-wrap items-center gap-2 pt-1">
                        <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-sage-light px-2.5 py-1.5 text-xs font-bold text-forest hover:bg-forest-soft dark:border-emerald-800 dark:text-emerald-300">
                          <Camera className="h-3.5 w-3.5" /> Upload Photo
                          <input
                            type="file"
                            accept="image/jpeg,image/png,image/webp"
                            className="hidden"
                            onChange={(e) => {
                              const file = e.target.files?.[0];
                              if (file) handlePhotoUpload(l.id, file);
                            }}
                          />
                        </label>
                        {!['sold', 'reserved', 'pooled'].includes(l.status) && (
                          <Button size="sm" onClick={() => openMatchModal(l.id)}>
                            <Sparkles className="h-3.5 w-3.5" /> Match Buyers
                          </Button>
                        )}
                      </div>
                    </Card>
                  ))}
                </div>
              )}
            </div>
          )}

          {tab === 'pools' && (
            <div className="space-y-5">
              <Card>
                <h2 className="text-base font-extrabold">Create Collective Bulk Lot (Combine Multiple Farmers)</h2>
                <p className="mt-1 text-xs text-slate-500">
                  Select 2 or more same-crop lots from your assigned farmers. The backend combines them into one bulk lot with exact <code>Decimal</code> share percentages for each farmer.
                </p>
                {poolableLots.length < 2 ? (
                  <p className="mt-3 rounded-xl bg-amber-50 p-3 text-xs text-amber-900 dark:bg-amber-950/30 dark:text-amber-200">
                    You need at least <strong>2 available same-crop lots</strong> from your assigned farmers to form a collective pool. Use <strong>Assisted Listings → Create Crop Lot</strong> to add lots.
                  </p>
                ) : (
                  <form onSubmit={handleCreatePool} className="mt-4 space-y-3">
                    <div className="grid gap-3 sm:grid-cols-2">
                      <input
                        placeholder="Pool Title (e.g., Guntur Teja Collective Lot #1)"
                        value={poolTitle}
                        onChange={(e) => setPoolTitle(e.target.value)}
                        className="rounded-xl border border-sage-light px-3 py-2 text-sm dark:border-emerald-800 dark:bg-[#0e1714]"
                      />
                      <input
                        type="number"
                        step="0.5"
                        placeholder="Target Price ₹/kg (optional)"
                        value={poolExpectedPrice}
                        onChange={(e) => setPoolExpectedPrice(e.target.value)}
                        className="rounded-xl border border-sage-light px-3 py-2 text-sm dark:border-emerald-800 dark:bg-[#0e1714]"
                      />
                    </div>
                    <div className="grid gap-2 sm:grid-cols-2">
                      {poolableLots.map((l) => {
                        const checked = selectedPoolLotIds.includes(l.id);
                        return (
                          <label
                            key={l.id}
                            className={`flex cursor-pointer items-center justify-between gap-2 rounded-xl border p-3 text-xs ${
                              checked ? 'border-forest bg-emerald-50 dark:border-emerald-600 dark:bg-emerald-950/40' : 'border-sage-light dark:border-emerald-900'
                            }`}
                          >
                            <div className="flex items-center gap-2">
                              <input type="checkbox" checked={checked} onChange={() => togglePoolLot(l.id)} className="accent-forest" />
                              <div>
                                <p className="font-bold">{l.crop_name_en} — {l.variety_name}</p>
                                <p className="text-[11px] text-slate-500">{l.farmer_name} • {l.village}</p>
                              </div>
                            </div>
                            <span className="font-extrabold tabular-nums">{formatKg(l.quantity_kg)}</span>
                          </label>
                        );
                      })}
                    </div>
                    <Button type="submit" disabled={selectedPoolLotIds.length < 2}>
                      <Layers className="h-4 w-4" /> Create Collective Pool ({selectedPoolLotIds.length} lots selected)
                    </Button>
                  </form>
                )}
              </Card>

              <div className="space-y-3">
                {pools.map((pool) => (
                  <Card key={pool.id} className="space-y-3">
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div>
                        <span className="font-mono text-xs font-bold text-forest">{pool.pool_code}</span>
                        <h3 className="text-base font-extrabold">{pool.title}</h3>
                        <p className="text-xs text-slate-500">
                          {pool.crop_name} — {pool.variety_name} • Total: <strong>{formatKg(pool.total_quantity_kg)}</strong>
                          {pool.expected_price_per_kg ? ` • Target: ${formatINR(pool.expected_price_per_kg)}/kg` : ''}
                        </p>
                      </div>
                      <div className="flex flex-wrap items-center gap-2">
                        <StatusBadge status={pool.status} />
                        <Button size="sm" onClick={() => openMatchModal(pool.bulk_lot_id)}>
                          <Sparkles className="h-3.5 w-3.5" /> Match Buyers for Pool
                        </Button>
                      </div>
                    </div>
                    <div className="overflow-x-auto">
                      <table className="w-full min-w-[460px] text-left text-xs">
                        <thead className="border-b border-sage-light text-slate-500">
                          <tr><th className="py-1.5">Farmer</th><th className="py-1.5">Village</th><th className="py-1.5">Qty</th><th className="py-1.5">Share %</th><th className="py-1.5">Est. Payout</th></tr>
                        </thead>
                        <tbody>
                          {(pool.members || []).map((m: any) => (
                            <tr key={m.id} className="border-b border-sage-light/40 last:border-0">
                              <td className="py-1.5 font-bold">{m.farmer_name}</td>
                              <td className="py-1.5">{m.village}</td>
                              <td className="py-1.5 tabular-nums">{formatKg(m.contributed_qty_kg)}</td>
                              <td className="py-1.5 font-bold text-forest tabular-nums">{m.share_pct}%</td>
                              <td className="py-1.5 font-bold tabular-nums">{m.estimated_payout != null ? formatINR(m.estimated_payout) : '—'}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </Card>
                ))}
              </div>
            </div>
          )}

          {tab === 'deals' && (
            <div className="space-y-4">
              <CallRequestsPanel role="fpo" title="FPO ↔ Buyer 3-Way Call Requests" />
              {deals.length === 0 ? (
                <EmptyState icon={<ClipboardList className="h-6 w-6" />} title="No deals tracked yet" description="Deals involving your assigned farmers or collective pools will appear here." />
              ) : (
                deals.map((d) => (
                  <Card key={d.id} className="flex flex-wrap items-center justify-between gap-3">
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="font-bold text-forest">{d.deal_token_code}</span>
                        <StatusBadge status={d.status} />
                      </div>
                      <p className="text-xs text-slate-500">
                        {d.farmer_name} → {d.buyer_name} • {formatKg(d.agreed_quantity_kg)} • Net: <strong>{formatINR(d.net_amount)}</strong>
                      </p>
                    </div>
                    <div className="flex flex-wrap gap-2">
                      {['CONDITIONALLY_CONFIRMED', 'INSPECTION_PENDING'].includes(d.status) && (
                        <Button size="sm" onClick={() => setInspectDeal(d)}>
                          <ClipboardCheck className="h-3.5 w-3.5" /> Record Inspection
                        </Button>
                      )}
                      <Link to={`/conference/${d.id}`}>
                        <Button size="sm" variant="outline">3-Way Conference</Button>
                      </Link>
                    </div>
                  </Card>
                ))
              )}
            </div>
          )}
        </>
      )}

      {/* Create Crop Lot Modal */}
      <Modal open={createLotOpen} onClose={() => setCreateLotOpen(false)} title="Create Crop Lot for Assigned Farmer">
        <form onSubmit={handleCreateLot} className="space-y-3 text-xs">
          <label className="block">
            <span className="font-bold text-slate-600">Select Farmer</span>
            <select required value={lotForm.farmer_id} onChange={(e) => setLotForm({ ...lotForm, farmer_id: e.target.value })} className="mt-1 w-full rounded-lg border border-sage-light px-3 py-2 text-sm dark:bg-[#0e1714]">
              <option value="">— Select Farmer —</option>
              {farmers.map((f) => <option key={f.id} value={f.id}>{f.full_name} ({f.village})</option>)}
            </select>
          </label>
          <div className="grid grid-cols-2 gap-2.5">
            <label>
              <span className="font-bold text-slate-600">Crop</span>
              <input required value={lotForm.crop_slug} onChange={(e) => setLotForm({ ...lotForm, crop_slug: e.target.value })} placeholder="chilli / mango / paddy" className="mt-1 w-full rounded-lg border border-sage-light px-3 py-2 text-sm dark:bg-[#0e1714]" />
            </label>
            <label>
              <span className="font-bold text-slate-600">Variety</span>
              <input required value={lotForm.variety_name} onChange={(e) => setLotForm({ ...lotForm, variety_name: e.target.value })} placeholder="Teja (S17)" className="mt-1 w-full rounded-lg border border-sage-light px-3 py-2 text-sm dark:bg-[#0e1714]" />
            </label>
            <label>
              <span className="font-bold text-slate-600">Quantity</span>
              <input required type="number" step="0.1" min="0.1" value={lotForm.input_quantity} onChange={(e) => setLotForm({ ...lotForm, input_quantity: e.target.value })} className="mt-1 w-full rounded-lg border border-sage-light px-3 py-2 text-sm dark:bg-[#0e1714]" />
            </label>
            <label>
              <span className="font-bold text-slate-600">Unit</span>
              <select value={lotForm.input_unit} onChange={(e) => setLotForm({ ...lotForm, input_unit: e.target.value as any })} className="mt-1 w-full rounded-lg border border-sage-light px-3 py-2 text-sm dark:bg-[#0e1714]">
                <option value="kg">kg</option>
                <option value="quintal">Quintal (100 kg)</option>
                <option value="tonne">Tonne (1000 kg)</option>
              </select>
            </label>
            <label>
              <span className="font-bold text-slate-600">Village</span>
              <input required value={lotForm.village} onChange={(e) => setLotForm({ ...lotForm, village: e.target.value })} className="mt-1 w-full rounded-lg border border-sage-light px-3 py-2 text-sm dark:bg-[#0e1714]" />
            </label>
            <label>
              <span className="font-bold text-slate-600">Expected ₹/kg</span>
              <input type="number" step="0.5" value={lotForm.expected_price_per_kg} onChange={(e) => setLotForm({ ...lotForm, expected_price_per_kg: e.target.value })} className="mt-1 w-full rounded-lg border border-sage-light px-3 py-2 text-sm dark:bg-[#0e1714]" />
            </label>
          </div>
          <Button type="submit" className="w-full">Create &amp; Confirm Crop Lot</Button>
        </form>
      </Modal>

      {/* Match Registered Buyers Modal */}
      <Modal open={Boolean(matchLotId)} onClose={() => setMatchLotId(null)} title="Matching Registered Buyers" maxWidth="max-w-2xl">
        {!matchData ? (
          <p className="py-4 text-center text-sm text-slate-500">Searching real registered buyers...</p>
        ) : matchData.recommended_buyers?.length === 0 ? (
          <p className="py-4 text-sm text-amber-800">
            No matching registered buyers found ({matchData.diagnostics?.total_registered_buyers || 0} registered buyers checked, reason: <strong>{matchData.diagnostics?.no_match_reason || 'crop_mismatch'}</strong>).
          </p>
        ) : (
          <div className="space-y-3 text-xs">
            {matchData.recommended_buyers.map((b: any) => (
              <div key={b.buyer_id} className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-sage-light p-3">
                <div>
                  <p className="text-sm font-bold">{b.business_name}</p>
                  <p className="text-slate-500">{b.city}, {b.district} • Capacity {formatKg(b.purchase_capacity_kg)} {b.max_price_per_kg ? `• ≤ ₹${b.max_price_per_kg}/kg` : ''}</p>
                  <p className="mt-0.5 text-emerald-700"><CheckCircle2 className="mr-1 inline h-3 w-3" /> {Math.round(b.match_score)}% match</p>
                </div>
                {b.proposal_status ? (
                  <StatusBadge status={b.proposal_status} />
                ) : (
                  <Button size="sm" disabled={sendingProposal} onClick={() => sendProposal(matchData.lot_id, [b.buyer_id])}>
                    <Send className="h-3.5 w-3.5" /> Send Proposal
                  </Button>
                )}
              </div>
            ))}
          </div>
        )}
      </Modal>

      {/* Quality Inspection Modal */}
      <Modal open={Boolean(inspectDeal)} onClose={() => setInspectDeal(null)} title={`Record Field Inspection — ${inspectDeal?.deal_token_code || ''}`}>
        <form onSubmit={submitInspection} className="space-y-3 text-xs">
          <select value={insForm.result} onChange={(e) => setInsForm({ ...insForm, result: e.target.value })} className="w-full rounded-lg border border-sage-light px-3 py-2 text-sm dark:bg-[#0e1714]">
            <option value="accepted">Produce Accepted</option>
            <option value="renegotiate">Renegotiation Required</option>
            <option value="rejected">Rejected / Disputed</option>
          </select>
          <input type="number" step="0.1" placeholder="Measured Moisture %" value={insForm.measured_moisture_pct} onChange={(e) => setInsForm({ ...insForm, measured_moisture_pct: e.target.value })} className="w-full rounded-lg border border-sage-light px-3 py-2 text-sm dark:bg-[#0e1714]" />
          <textarea rows={2} placeholder="Inspection notes..." value={insForm.notes} onChange={(e) => setInsForm({ ...insForm, notes: e.target.value })} className="w-full rounded-lg border border-sage-light px-3 py-2 text-sm dark:bg-[#0e1714]" />
          <Button type="submit" className="w-full">Save Physical Inspection</Button>
        </form>
      </Modal>
    </DashboardLayout>
  );
};
