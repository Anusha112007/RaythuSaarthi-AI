import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { CheckCircle2, Inbox, Mic, PhoneCall, Save, Settings2, XCircle } from 'lucide-react';
import { Button, Card, StatusBadge } from './UI';
import { useApp } from '../contexts/AppContext';
import { apiFetch, formatINR, formatKg } from '../services/api';

interface Props {
  onOpenBidForAuctionId?: (auctionId: string, prop: any) => void;
  onProfileSaved?: () => void;
}

export const BuyerPurchasingProfileCard: React.FC<Props> = ({ onProfileSaved }) => {
  const { pushToast } = useApp();
  const [profile, setProfile] = useState<any>(null);
  const [open, setOpen] = useState(false);
  const [saving, setSaving] = useState(false);
  const [form, setForm] = useState({
    crop_name: 'Red Chilli',
    crop_subtype: 'dried_red',
    varieties: 'Teja (S17)',
    required_quantity: '5000',
    quantity_unit: 'kg' as 'kg' | 'quintal' | 'tonne',
    max_price_per_kg: '175',
    procurement_area: 'Guntur',
    quality_requirement: 'Sun-dried, low moisture',
    transport_preference: 'buyer_pickup',
    payment_preference: 'RTGS / NEFT within 48h',
    is_available: true,
    call_opt_in: true,
  });

  const load = useCallback(async () => {
    try {
      const p = await apiFetch('/api/buyers/me/purchasing-profile');
      setProfile(p);
      const first = p.preferences?.[0];
      if (first) {
        setForm({
          crop_name: first.crop_name || 'Red Chilli',
          crop_subtype: first.crop_subtype || 'any',
          varieties: (first.preferred_varieties || []).join(', '),
          required_quantity: String(first.required_qty_kg || first.max_qty_kg || 5000),
          quantity_unit: 'kg',
          max_price_per_kg: first.max_price_per_kg ? String(first.max_price_per_kg) : '',
          procurement_area: p.procurement_area || (first.preferred_districts || []).join(', ') || p.district || '',
          quality_requirement: first.quality_requirement || p.quality_requirement || '',
          transport_preference: first.transport_preference || p.transport_preference || 'buyer_pickup',
          payment_preference: p.payment_preference || 'Bank Transfer / NEFT',
          is_available: Boolean(p.is_available),
          call_opt_in: Boolean(p.call_opt_in),
        });
      } else {
        setOpen(true); // auto-expand if purchasing profile is incomplete!
      }
    } catch {
      // ignore
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      const qtyNum = Number(form.required_quantity || 5000);
      const saved = await apiFetch('/api/buyers/me/purchasing-profile', {
        method: 'PUT',
        body: JSON.stringify({
          procurement_area: form.procurement_area,
          quality_requirement: form.quality_requirement,
          transport_preference: form.transport_preference,
          payment_preference: form.payment_preference,
          is_available: form.is_available,
          call_opt_in: form.call_opt_in,
          preferences: [
            {
              crop_name: form.crop_name,
              crop_subtype: form.crop_subtype,
              preferred_varieties: form.varieties.split(',').map((s) => s.trim()).filter(Boolean),
              preferred_districts: form.procurement_area.split(',').map((s) => s.trim()).filter(Boolean),
              required_quantity: qtyNum,
              quantity_unit: form.quantity_unit,
              min_qty_kg: 1,
              max_qty_kg: qtyNum * (form.quantity_unit === 'tonne' ? 1000 : form.quantity_unit === 'quintal' ? 100 : 1),
              max_price_per_kg: form.max_price_per_kg ? Number(form.max_price_per_kg) : null,
              quality_requirement: form.quality_requirement,
              transport_preference: form.transport_preference,
            },
          ],
        }),
      });
      setProfile(saved);
      setOpen(false);
      pushToast('Purchasing profile saved! You are now discoverable by matching farmers.', 'success');
      onProfileSaved?.();
    } catch (err: any) {
      pushToast(err.message || 'Could not save purchasing profile', 'error');
    } finally {
      setSaving(false);
    }
  };

  return (
    <Card className={profile?.profile_completed ? 'border-emerald-200 dark:border-emerald-900' : 'border-amber-300 bg-amber-50/40 dark:border-amber-800'}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <Settings2 className="h-4 w-4 text-forest" />
            <h2 className="text-base font-extrabold">Purchasing Profile (For Dynamic Matching)</h2>
            {profile?.profile_completed ? (
              <span className="inline-flex items-center gap-1 rounded-full bg-emerald-100 px-2 py-0.5 text-[10px] font-bold text-emerald-800">
                <CheckCircle2 className="h-3 w-3" /> Complete &amp; Discoverable
              </span>
            ) : (
              <span className="rounded-full bg-amber-200 px-2 py-0.5 text-[10px] font-bold text-amber-900">
                Incomplete — Farmers cannot match yet
              </span>
            )}
          </div>
          {profile?.preferences?.[0] && (
            <p className="mt-1 text-xs text-slate-600 dark:text-slate-300">
              Buying <strong>{profile.preferences[0].crop_name}</strong> ({(profile.preferences[0].preferred_varieties || []).join(', ') || 'All varieties'}) •
              Capacity <strong>{formatKg(profile.preferences[0].remaining_capacity_kg || profile.preferences[0].max_qty_kg)}</strong> •
              Budget <strong>{profile.preferences[0].max_price_per_kg ? `Up to ₹${profile.preferences[0].max_price_per_kg}/kg` : 'Flexible'}</strong> •
              Area: <strong>{profile.procurement_area}</strong>
            </p>
          )}
        </div>
        <div className="flex flex-wrap gap-2">
          <Link to="/voice?role=buyer">
            <Button size="sm" variant="secondary">
              <Mic className="h-3.5 w-3.5" /> Buyer AI Voice Agent
            </Button>
          </Link>
          <Button size="sm" variant="outline" onClick={() => setOpen((v) => !v)}>
            {open ? 'Hide Form' : 'Edit Requirements'}
          </Button>
        </div>
      </div>

      {open && (
        <form onSubmit={handleSave} className="mt-4 grid gap-3 border-t border-sage-light/70 pt-4 text-xs sm:grid-cols-2 lg:grid-cols-3">
          <label>
            <span className="font-bold text-slate-600">Preferred Crop</span>
            <input required value={form.crop_name} onChange={(e) => setForm({ ...form, crop_name: e.target.value })} placeholder="Red Chilli / Paddy / Cotton" className="mt-1 w-full rounded-lg border border-sage-light px-3 py-2 dark:bg-[#0e1714]" />
          </label>
          <label>
            <span className="font-bold text-slate-600">Crop Subtype</span>
            <select value={form.crop_subtype} onChange={(e) => setForm({ ...form, crop_subtype: e.target.value })} className="mt-1 w-full rounded-lg border border-sage-light px-3 py-2 dark:bg-[#0e1714]">
              <option value="any">Any / All</option>
              <option value="dried_red">Dried Red Chilli (ఎండు మిర్చి)</option>
              <option value="fresh_green">Fresh Green Chilli (పచ్చి మిర్చి)</option>
            </select>
          </label>
          <label>
            <span className="font-bold text-slate-600">Accepted Varieties (comma-separated)</span>
            <input value={form.varieties} onChange={(e) => setForm({ ...form, varieties: e.target.value })} placeholder="Teja (S17), All" className="mt-1 w-full rounded-lg border border-sage-light px-3 py-2 dark:bg-[#0e1714]" />
          </label>
          <label>
            <span className="font-bold text-slate-600">Required Quantity</span>
            <div className="mt-1 flex gap-1.5">
              <input type="number" required min="1" value={form.required_quantity} onChange={(e) => setForm({ ...form, required_quantity: e.target.value })} className="w-full rounded-lg border border-sage-light px-3 py-2 dark:bg-[#0e1714]" />
              <select value={form.quantity_unit} onChange={(e) => setForm({ ...form, quantity_unit: e.target.value as any })} className="rounded-lg border border-sage-light px-2 py-2 dark:bg-[#0e1714]">
                <option value="kg">kg</option>
                <option value="quintal">quintal</option>
                <option value="tonne">tonne</option>
              </select>
            </div>
          </label>
          <label>
            <span className="font-bold text-slate-600">Max Price / kg (₹, optional)</span>
            <input type="number" step="0.5" value={form.max_price_per_kg} onChange={(e) => setForm({ ...form, max_price_per_kg: e.target.value })} placeholder="175" className="mt-1 w-full rounded-lg border border-sage-light px-3 py-2 dark:bg-[#0e1714]" />
          </label>
          <label>
            <span className="font-bold text-slate-600">Procurement Area / Districts</span>
            <input value={form.procurement_area} onChange={(e) => setForm({ ...form, procurement_area: e.target.value })} placeholder="Guntur, Tenali" className="mt-1 w-full rounded-lg border border-sage-light px-3 py-2 dark:bg-[#0e1714]" />
          </label>
          <div className="flex flex-wrap items-center gap-4 sm:col-span-2 lg:col-span-3">
            <label className="flex items-center gap-2 font-semibold">
              <input type="checkbox" checked={form.is_available} onChange={(e) => setForm({ ...form, is_available: e.target.checked })} className="accent-forest" />
              Active &amp; Available for Matching
            </label>
            <label className="flex items-center gap-2 font-semibold">
              <input type="checkbox" checked={form.call_opt_in} onChange={(e) => setForm({ ...form, call_opt_in: e.target.checked })} className="accent-forest" />
              Opt in to AI Voice Auction Calls
            </label>
            <Button type="submit" size="sm" disabled={saving} className="ml-auto">
              <Save className="h-3.5 w-3.5" /> {saving ? 'Saving...' : 'Save Purchasing Profile'}
            </Button>
          </div>
        </form>
      )}
    </Card>
  );
};

export const IncomingProposalsCard: React.FC<Props> = ({ onOpenBidForAuctionId }) => {
  const { lastWsEvent, wsReconnectCount, pushToast } = useApp();
  const [proposals, setProposals] = useState<any[]>([]);
  const [sellerFilter, setSellerFilter] = useState<'ALL' | 'FARMER' | 'FPO'>('ALL');

  const load = useCallback(async () => {
    try {
      const qs = sellerFilter === 'ALL' ? '' : `?seller_type=${sellerFilter}`;
      const res = await apiFetch<{ proposals: any[] }>(`/api/buyers/me/proposals${qs}`);
      setProposals(res.proposals || []);
    } catch {
      // ignore
    }
  }, [sellerFilter]);

  useEffect(() => {
    load();
  }, [load, lastWsEvent?.ts, wsReconnectCount]);

  const decline = async (propId: string) => {
    try {
      await apiFetch(`/api/buyers/me/proposals/${propId}/decline`, {
        method: 'POST',
        body: JSON.stringify({ reason: 'Declined by buyer' }),
      });
      pushToast('Proposal declined.', 'info');
      await load();
    } catch (e: any) {
      pushToast(e.message, 'error');
    }
  };

  const requestCall = async (p: any) => {
    try {
      const res = await apiFetch('/api/call-requests', {
        method: 'POST',
        body: JSON.stringify({
          auction_id: p.auction_id,
          farmer_id: p.farmer_id,
          buyer_id: p.buyer_id,
          bid_id: p.bid?.bid_id,
          initiated_by_role: 'buyer',
          note: 'Buyer requested a 3-way call regarding incoming proposal',
        }),
      });
      pushToast(`Call request ${res.call_request.request_code} sent to Farmer!`, 'success');
    } catch (e: any) {
      pushToast(e.message, 'error');
    }
  };

  if (proposals.length === 0 && sellerFilter === 'ALL') return null;

  return (
    <Card className="border-blue-200 dark:border-blue-900">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Inbox className="h-4 w-4 text-blue-700 dark:text-blue-400" />
          <h2 className="text-base font-extrabold">Incoming Proposals (Farmers &amp; FPOs)</h2>
          <span className="rounded-full bg-blue-100 px-2 py-0.5 text-[10px] font-bold text-blue-800">
            {proposals.filter((p) => p.status === 'sent').length} new
          </span>
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          {(['ALL', 'FARMER', 'FPO'] as const).map((f) => (
            <button
              key={f}
              type="button"
              onClick={() => setSellerFilter(f)}
              className={`rounded-full px-2.5 py-1 text-[11px] font-bold transition ${
                sellerFilter === f
                  ? f === 'FPO'
                    ? 'bg-emerald-700 text-white'
                    : 'bg-blue-700 text-white'
                  : 'bg-slate-100 text-slate-600 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-300'
              }`}
            >
              {f === 'ALL' ? 'All' : f === 'FARMER' ? 'Individual Farmer' : 'FPO Collective'}
            </button>
          ))}
          <Button size="sm" variant="ghost" onClick={load}>Refresh</Button>
        </div>
      </div>
      <div className="mt-3 space-y-2.5">
        {proposals.length === 0 && (
          <p className="rounded-xl bg-canvas p-4 text-center text-xs text-slate-500 dark:bg-[#0e1714]">
            No {sellerFilter === 'FPO' ? 'FPO Collective' : 'Individual Farmer'} proposals yet.
          </p>
        )}
        {proposals.map((p) => {
          const isFpo = p.seller_type === 'FPO';
          return (
          <div key={p.id} className={`flex flex-wrap items-center justify-between gap-3 rounded-xl border p-3.5 text-xs dark:bg-[#0e1714] ${isFpo ? 'border-emerald-300 bg-emerald-50/40 dark:border-emerald-800' : 'border-sage-light/70 bg-canvas dark:border-emerald-900'}`}>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-mono font-bold text-blue-700">{p.proposal_code}</span>
                <span className={`rounded-full px-2 py-0.5 text-[10px] font-bold uppercase ${isFpo ? 'bg-emerald-700 text-white' : 'bg-slate-200 text-slate-700 dark:bg-slate-700 dark:text-slate-200'}`}>
                  {isFpo ? `FPO Collective Lot (${p.contributing_farmers_count || 1} farmers)` : 'Individual Farmer'}
                </span>
                <StatusBadge status={p.status} />
              </div>
              <p className="mt-1 text-sm font-bold">
                {p.crop_name} — {p.variety_name} • {formatKg(p.quantity_kg)}
              </p>
              <p className="text-slate-500">
                {isFpo ? 'FPO' : 'Farmer'}: <strong>{isFpo ? (p.fpo_name || p.farmer_name) : p.farmer_name}</strong> ({p.farmer_location}) • Expected: <strong>{p.expected_price_per_kg ? formatINR(p.expected_price_per_kg) : 'Open'}/kg</strong> • Quality: {p.declared_quality}
              </p>
              {p.bid && (
                <p className="mt-0.5 font-semibold text-emerald-700">
                  Your Bid: {formatINR(p.bid.offered_price_per_kg)}/kg (Net {formatINR(p.bid.net_amount)})
                </p>
              )}
            </div>
            <div className="flex flex-wrap gap-2">
              {p.status !== 'declined' && p.auction_id && onOpenBidForAuctionId && (
                <Button size="sm" onClick={() => onOpenBidForAuctionId(p.auction_id, p)}>
                  {p.bid ? 'Update Bid' : 'Submit Bid'}
                </Button>
              )}
              {p.auction_id && p.buyer_id && (
                <Link to={`/voice/buyer/${p.auction_id}/${p.buyer_id}`}>
                  <Button size="sm" variant="secondary"><Mic className="h-3.5 w-3.5" /> Voice Bid</Button>
                </Link>
              )}
              {p.auction_id && (
                <Button size="sm" variant="outline" onClick={() => requestCall(p)}>
                  <PhoneCall className="h-3.5 w-3.5" /> Call
                </Button>
              )}
              {p.status === 'sent' && (
                <Button size="sm" variant="ghost" onClick={() => decline(p.id)}>
                  <XCircle className="h-3.5 w-3.5" /> Decline
                </Button>
              )}
            </div>
          </div>
          );
        })}
      </div>
    </Card>
  );
};
