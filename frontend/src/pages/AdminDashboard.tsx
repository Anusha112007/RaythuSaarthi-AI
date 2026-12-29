import React, { useCallback, useEffect, useState } from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  BadgeCheck,
  Download,
  FileCheck2,
  Gavel,
  LayoutDashboard,
  MessageSquareWarning,
  PhoneCall,
  RefreshCcw,
  Settings,
  ShieldAlert,
  Users,
} from 'lucide-react';
import { DashboardLayout, NavItem } from '../layouts/DashboardLayout';
import { Button, Card, SkeletonRow, StatCard, StatusBadge } from '../components/UI';
import { useApp } from '../contexts/AppContext';
import { apiFetch, downloadPdfWithAuth, formatINR, formatKg } from '../services/api';
import { Auction, BuyerRecord, Deal } from '../types';

export const AdminDashboard: React.FC = () => {
  const { pushToast, lastWsEvent } = useApp();
  const [tab, setTab] = useState('overview');
  const [analytics, setAnalytics] = useState<any>(null);
  const [farmers, setFarmers] = useState<any[]>([]);
  const [buyers, setBuyers] = useState<BuyerRecord[]>([]);
  const [auctions, setAuctions] = useState<Auction[]>([]);
  const [deals, setDeals] = useState<Deal[]>([]);
  const [calls, setCalls] = useState<any[]>([]);
  const [complaints, setComplaints] = useState<any[]>([]);
  const [audits, setAudits] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);

  const loadAll = useCallback(async () => {
    try {
      const [an, f, b, a, d, c, cm, au] = await Promise.all([
        apiFetch('/api/admin/analytics'),
        apiFetch('/api/farmers'),
        apiFetch('/api/buyers'),
        apiFetch('/api/auctions'),
        apiFetch('/api/deals'),
        apiFetch('/api/admin/calls'),
        apiFetch('/api/complaints'),
        apiFetch('/api/admin/audit-logs'),
      ]);
      setAnalytics(an);
      setFarmers(f);
      setBuyers(b);
      setAuctions(a);
      setDeals(d);
      setCalls(c);
      setComplaints(cm);
      setAudits(au);
    } catch (e: any) {
      pushToast(e.message || 'Failed loading admin data', 'error');
    } finally {
      setLoading(false);
    }
  }, [pushToast]);

  useEffect(() => {
    loadAll();
  }, [loadAll, lastWsEvent?.ts]);

  const reviewBuyer = async (buyerId: string, status: 'approved' | 'rejected') => {
    try {
      await apiFetch(`/api/admin/buyers/${buyerId}/verify`, {
        method: 'POST',
        body: JSON.stringify({ status, review_notes: `Reviewed by admin (${status})` }),
      });
      pushToast(`Buyer ${status}.`, 'success');
      await loadAll();
    } catch (e: any) {
      pushToast(e.message, 'error');
    }
  };

  const simulateCall = async (auctionId?: string) => {
    try {
      const res = await apiFetch('/api/telephony/simulate-call', {
        method: 'POST',
        body: JSON.stringify({ auction_id: auctionId, participant_role: 'buyer', notes: 'Admin triggered simulation test' }),
      });
      pushToast(`${res.notice} (${res.provider_call_sid})`, 'info');
      await loadAll();
    } catch (e: any) {
      pushToast(e.message, 'error');
    }
  };

  const resolveComplaint = async (id: string) => {
    try {
      await apiFetch(`/api/complaints/${id}`, {
        method: 'PATCH',
        body: JSON.stringify({ status: 'resolved', resolution_notes: 'Reviewed and resolved by admin.' }),
      });
      pushToast('Complaint marked resolved.', 'success');
      await loadAll();
    } catch (e: any) {
      pushToast(e.message, 'error');
    }
  };

  const resetDemo = async () => {
    if (!window.confirm('Reset database to original demo dataset?')) return;
    try {
      await apiFetch('/api/admin/demo/reset', { method: 'POST' });
      pushToast('Demo dataset restored.', 'success');
      await loadAll();
    } catch (e: any) {
      pushToast(e.message, 'error');
    }
  };

  const pendingVerifications = buyers.filter((b) => b.verification_status === 'pending').length;

  const navItems: NavItem[] = [
    { id: 'overview', label: 'Overview', icon: <LayoutDashboard className="h-4 w-4" /> },
    { id: 'verifications', label: 'Buyer Verification', icon: <BadgeCheck className="h-4 w-4" />, badge: pendingVerifications },
    { id: 'auctions', label: 'Live Auctions', icon: <Gavel className="h-4 w-4" /> },
    { id: 'farmers', label: 'Farmers', icon: <Users className="h-4 w-4" /> },
    { id: 'deals', label: 'Deals & Export', icon: <FileCheck2 className="h-4 w-4" /> },
    { id: 'calls', label: 'Voice Calls', icon: <PhoneCall className="h-4 w-4" /> },
    { id: 'disputes', label: 'Disputes', icon: <MessageSquareWarning className="h-4 w-4" /> },
    { id: 'audit', label: 'Audit & Settings', icon: <Settings className="h-4 w-4" /> },
  ];

  return (
    <DashboardLayout
      title="Admin Control Room"
      subtitle="Real database metrics • Live WebSocket auction monitoring"
      navItems={navItems}
      activeTab={tab}
      onSelectTab={setTab}
    >
      {loading ? (
        <SkeletonRow count={5} />
      ) : (
        <>
          {tab === 'overview' && analytics && (
            <div className="space-y-6">
              <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
                <StatCard label="Registered Farmers" value={analytics.kpis.registered_farmers} icon={<Users className="h-5 w-5" />} />
                <StatCard label="Verified Buyers" value={analytics.kpis.verified_buyers} sub={`${analytics.kpis.pending_buyers} pending`} icon={<BadgeCheck className="h-5 w-5" />} />
                <StatCard label="Active Auctions" value={analytics.kpis.active_auctions} sub={`${analytics.kpis.bids_received} total bids`} icon={<Gavel className="h-5 w-5" />} accent="amber" />
                <StatCard label="Completed Deals" value={analytics.kpis.completed_deals} sub={`${analytics.kpis.pending_inspections} pending inspection`} icon={<FileCheck2 className="h-5 w-5" />} />
              </div>

              <div className="grid gap-6 lg:grid-cols-2">
                <Card>
                  <h2 className="mb-4 text-base font-bold">Auctions by Lifecycle State</h2>
                  <div className="h-64 w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={analytics.auctions_by_status}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#d5e2d8" />
                        <XAxis dataKey="status" tick={{ fontSize: 10 }} />
                        <YAxis allowDecimals={false} />
                        <Tooltip />
                        <Bar dataKey="count" fill="#166534" radius={[6, 6, 0, 0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                </Card>

                <Card>
                  <h2 className="mb-4 text-base font-bold">Listed Volume by Crop (kg)</h2>
                  <div className="h-64 w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={analytics.volume_by_crop}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#d5e2d8" />
                        <XAxis dataKey="crop" tick={{ fontSize: 11 }} />
                        <YAxis />
                        <Tooltip formatter={(v: any) => formatKg(v)} />
                        <Bar dataKey="quantity_kg" fill="#D97706" radius={[6, 6, 0, 0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                </Card>
              </div>
            </div>
          )}

          {tab === 'verifications' && (
            <div className="space-y-4">
              {buyers.map((b) => (
                <Card key={b.id} className="flex flex-wrap items-center justify-between gap-4">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-base font-bold">{b.business_name}</span>
                      <StatusBadge status={b.verification_status} />
                    </div>
                    <p className="text-xs text-slate-500">
                      {b.city}, {b.district} • GST: {b.gst_number || '—'} • License: {b.mandi_license || '—'} • Opt-In: {b.call_opt_in ? 'Yes' : 'No'} • Reliability: {b.reliability_score}/100
                    </p>
                  </div>
                  {b.verification_status === 'pending' && (
                    <div className="flex gap-2">
                      <Button size="sm" onClick={() => reviewBuyer(b.id, 'approved')}>Approve</Button>
                      <Button size="sm" variant="danger" onClick={() => reviewBuyer(b.id, 'rejected')}>Reject</Button>
                    </div>
                  )}
                </Card>
              ))}
            </div>
          )}

          {tab === 'auctions' && (
            <div className="space-y-4">
              {auctions.map((a) => (
                <Card key={a.id}>
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <div className="flex items-center gap-2"><span className="font-extrabold text-forest">{a.auction_code}</span><StatusBadge status={a.status} /></div>
                      <p className="mt-1 text-sm font-bold">{a.lot.crop_name_en} ({a.lot.variety_name}) • {formatKg(a.lot.quantity_kg)} • {a.lot.village}</p>
                      <p className="text-xs text-slate-500">Round {a.auction_round} • Matched: {a.participants_count} • Active Bids: {a.active_bids_count}</p>
                    </div>
                    <Button size="sm" variant="outline" onClick={() => simulateCall(a.id)}>
                      <PhoneCall className="h-3.5 w-3.5" /> Simulate Call Event
                    </Button>
                  </div>
                </Card>
              ))}
            </div>
          )}

          {tab === 'farmers' && (
            <Card className="overflow-x-auto p-0">
              <table className="w-full min-w-[600px] text-left text-sm">
                <thead className="border-b border-sage-light bg-canvas text-xs uppercase text-slate-500 dark:border-emerald-900 dark:bg-[#0e1714]">
                  <tr><th className="px-4 py-3">Name</th><th className="px-4 py-3">Phone</th><th className="px-4 py-3">Village / District</th><th className="px-4 py-3">Language</th></tr>
                </thead>
                <tbody>
                  {farmers.map((f) => (
                    <tr key={f.id} className="border-b border-sage-light/40 last:border-0 dark:border-emerald-900/40">
                      <td className="px-4 py-3 font-bold">{f.full_name}</td>
                      <td className="px-4 py-3">{f.phone}</td>
                      <td className="px-4 py-3">{f.village}, {f.district}</td>
                      <td className="px-4 py-3 uppercase">{f.preferred_language}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </Card>
          )}

          {tab === 'deals' && (
            <div className="space-y-4">
              <div className="flex flex-wrap gap-2">
                <Button size="sm" variant="outline" onClick={() => downloadPdfWithAuth('/api/admin/export/deals.csv', 'rythusaarathi_deals.csv')}>
                  <Download className="h-3.5 w-3.5" /> Export Deals CSV
                </Button>
                <Button size="sm" variant="outline" onClick={() => downloadPdfWithAuth('/api/admin/export/auctions.csv', 'rythusaarathi_auctions.csv')}>
                  <Download className="h-3.5 w-3.5" /> Export Auctions CSV
                </Button>
              </div>
              {deals.map((d) => (
                <Card key={d.id} className="flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <div className="flex items-center gap-2"><span className="font-extrabold text-forest">{d.deal_token_code}</span><StatusBadge status={d.status} /></div>
                    <p className="text-xs text-slate-500">{d.farmer_name} → {d.buyer_name} • {formatKg(d.agreed_quantity_kg)} • Net: {formatINR(d.net_amount)}</p>
                  </div>
                  <Button size="sm" variant="secondary" onClick={() => downloadPdfWithAuth(`/api/deals/${d.id}/token.pdf`, `${d.deal_token_code}.pdf`)}>PDF Token</Button>
                </Card>
              ))}
            </div>
          )}

          {tab === 'calls' && (
            <Card className="overflow-x-auto p-0">
              <table className="w-full min-w-[640px] text-left text-sm">
                <thead className="border-b border-sage-light bg-canvas text-xs uppercase text-slate-500 dark:border-emerald-900 dark:bg-[#0e1714]">
                  <tr><th className="px-4 py-3">Call SID</th><th className="px-4 py-3">Provider</th><th className="px-4 py-3">Role</th><th className="px-4 py-3">Status</th><th className="px-4 py-3">Mode</th></tr>
                </thead>
                <tbody>
                  {calls.map((c) => (
                    <tr key={c.id} className="border-b border-sage-light/40 last:border-0 dark:border-emerald-900/40">
                      <td className="px-4 py-3 font-mono text-xs">{c.provider_call_sid}</td>
                      <td className="px-4 py-3 capitalize">{c.provider}</td>
                      <td className="px-4 py-3 capitalize">{c.participant_role}</td>
                      <td className="px-4 py-3"><StatusBadge status={c.status} /></td>
                      <td className="px-4 py-3 text-xs font-bold text-amberwarm">{c.is_simulated ? 'Simulated' : 'Live'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </Card>
          )}

          {tab === 'disputes' && (
            <div className="space-y-3">
              {complaints.map((c) => (
                <Card key={c.id} className="flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <div className="flex items-center gap-2"><span className="font-bold">{c.subject}</span><StatusBadge status={c.status} /></div>
                    <p className="text-xs text-slate-500">{c.category} • {c.description}</p>
                  </div>
                  {c.status !== 'resolved' && <Button size="sm" onClick={() => resolveComplaint(c.id)}>Mark Resolved</Button>}
                </Card>
              ))}
            </div>
          )}

          {tab === 'audit' && analytics && (
            <div className="space-y-6">
              <Card>
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <h2 className="text-base font-bold">Integration Health & Modes</h2>
                    <p className="text-xs text-slate-500">Secrets are never exposed to the browser.</p>
                  </div>
                  <Button size="sm" variant="danger" onClick={resetDemo}><RefreshCcw className="h-3.5 w-3.5" /> Reset Demo DB</Button>
                </div>
                <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-3 text-xs">
                  {Object.entries(analytics.integrations).map(([k, v]: [string, any]) => (
                    <div key={k} className="rounded-xl border border-sage-light p-3 dark:border-emerald-900">
                      <p className="font-bold uppercase text-forest dark:text-emerald-300">{k}</p>
                      <p className="mt-1">Mode: <strong>{v.mode || v.engine}</strong></p>
                    </div>
                  ))}
                </div>
              </Card>
              <Card className="overflow-x-auto p-0">
                <div className="flex items-center gap-2 border-b border-sage-light px-4 py-3 text-sm font-bold dark:border-emerald-900">
                  <ShieldAlert className="h-4 w-4 text-forest" /> Recent Security & Financial Audit Log
                </div>
                <table className="w-full min-w-[600px] text-left text-xs">
                  <thead className="bg-canvas uppercase text-slate-500 dark:bg-[#0e1714]">
                    <tr><th className="px-4 py-2.5">Action</th><th className="px-4 py-2.5">Role</th><th className="px-4 py-2.5">Entity</th><th className="px-4 py-2.5">Timestamp</th></tr>
                  </thead>
                  <tbody>
                    {audits.slice(0, 25).map((a) => (
                      <tr key={a.id} className="border-t border-sage-light/40 dark:border-emerald-900/40">
                        <td className="px-4 py-2 font-mono">{a.action}</td>
                        <td className="px-4 py-2 capitalize">{a.actor_role}</td>
                        <td className="px-4 py-2">{a.entity_type}</td>
                        <td className="px-4 py-2 text-slate-500">{new Date(a.created_at).toLocaleString()}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </Card>
            </div>
          )}
        </>
      )}
    </DashboardLayout>
  );
};
