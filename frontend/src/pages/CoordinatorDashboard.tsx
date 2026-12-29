import React, { useCallback, useEffect, useState } from 'react';
import { ClipboardList, LayoutDashboard, Sprout, UserPlus, Users } from 'lucide-react';
import { DashboardLayout, NavItem } from '../layouts/DashboardLayout';
import { Button, Card, SkeletonRow, StatCard, StatusBadge } from '../components/UI';
import { useApp } from '../contexts/AppContext';
import { apiFetch, formatKg } from '../services/api';
import { CropLot, Deal } from '../types';

export const CoordinatorDashboard: React.FC = () => {
  const { user, pushToast } = useApp();
  const [tab, setTab] = useState('overview');
  const [farmers, setFarmers] = useState<any[]>([]);
  const [lots, setLots] = useState<CropLot[]>([]);
  const [deals, setDeals] = useState<Deal[]>([]);
  const [loading, setLoading] = useState(true);

  const [newFarmer, setNewFarmer] = useState({
    full_name: '',
    phone: '',
    village: 'Tenali',
    district: 'Guntur',
    land_area_acres: '3.5',
    preferred_language: 'te',
    consent_granted: true,
    consent_note: 'Verbal consent recorded in field visit',
  });

  const loadAll = useCallback(async () => {
    try {
      const [f, l, d] = await Promise.all([
        apiFetch('/api/farmers'),
        apiFetch('/api/lots'),
        apiFetch('/api/deals'),
      ]);
      setFarmers(f);
      setLots(l);
      setDeals(d);
    } catch (e: any) {
      pushToast(e.message || 'Failed loading coordinator data', 'error');
    } finally {
      setLoading(false);
    }
  }, [pushToast]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const registerFarmer = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await apiFetch('/api/farmers', {
        method: 'POST',
        body: JSON.stringify({ ...newFarmer, land_area_acres: Number(newFarmer.land_area_acres || 1) }),
      });
      pushToast('Farmer registered with recorded consent!', 'success');
      setNewFarmer({ ...newFarmer, full_name: '', phone: '' });
      await loadAll();
      setTab('farmers');
    } catch (err: any) {
      pushToast(err.message, 'error');
    }
  };

  const navItems: NavItem[] = [
    { id: 'overview', label: 'Overview', icon: <LayoutDashboard className="h-4 w-4" /> },
    { id: 'register', label: 'Register Farmer', icon: <UserPlus className="h-4 w-4" /> },
    { id: 'farmers', label: 'Assigned Farmers', icon: <Users className="h-4 w-4" />, badge: farmers.length },
    { id: 'lots', label: 'Assisted Listings', icon: <Sprout className="h-4 w-4" />, badge: lots.length },
    { id: 'deals', label: 'Transactions', icon: <ClipboardList className="h-4 w-4" />, badge: deals.length },
  ];

  return (
    <DashboardLayout
      title={user?.coordinator?.fpo_name || 'FPO Coordinator Portal'}
      subtitle="Assisted farmer onboarding with consent & field verification"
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
              <div className="grid gap-4 sm:grid-cols-3">
                <StatCard label="Assigned Farmers" value={farmers.length} icon={<Users className="h-5 w-5" />} />
                <StatCard label="Assisted Lots" value={lots.length} icon={<Sprout className="h-5 w-5" />} accent="amber" />
                <StatCard label="Tracked Deals" value={deals.length} icon={<ClipboardList className="h-5 w-5" />} />
              </div>
              <Card>
                <h2 className="text-base font-bold">Field Support Scope</h2>
                <p className="mt-2 text-sm text-slate-600 dark:text-slate-300">
                  Register farmers with explicit consent, collect crop information accurately, upload supporting photos, and assist with physical quality verification. Collective selling aggregation is reserved as a modular future extension.
                </p>
              </Card>
            </div>
          )}

          {tab === 'register' && (
            <Card className="max-w-xl">
              <h2 className="text-lg font-extrabold">Register Farmer (With Consent)</h2>
              <form onSubmit={registerFarmer} className="mt-4 space-y-3 text-sm">
                <input required placeholder="Farmer Full Name" value={newFarmer.full_name} onChange={(e) => setNewFarmer({ ...newFarmer, full_name: e.target.value })} className="w-full rounded-xl border border-sage-light px-3 py-2 dark:border-emerald-800 dark:bg-[#0e1714]" />
                <input required placeholder="Phone Number" value={newFarmer.phone} onChange={(e) => setNewFarmer({ ...newFarmer, phone: e.target.value })} className="w-full rounded-xl border border-sage-light px-3 py-2 dark:border-emerald-800 dark:bg-[#0e1714]" />
                <div className="grid grid-cols-2 gap-3">
                  <input required placeholder="Village" value={newFarmer.village} onChange={(e) => setNewFarmer({ ...newFarmer, village: e.target.value })} className="w-full rounded-xl border border-sage-light px-3 py-2 dark:border-emerald-800 dark:bg-[#0e1714]" />
                  <input required placeholder="District" value={newFarmer.district} onChange={(e) => setNewFarmer({ ...newFarmer, district: e.target.value })} className="w-full rounded-xl border border-sage-light px-3 py-2 dark:border-emerald-800 dark:bg-[#0e1714]" />
                </div>
                <label className="flex items-start gap-2 text-xs text-slate-600 dark:text-slate-300">
                  <input type="checkbox" required checked={newFarmer.consent_granted} onChange={(e) => setNewFarmer({ ...newFarmer, consent_granted: e.target.checked })} className="mt-0.5 accent-forest" />
                  <span>Confirmed that the farmer gave informed consent for RythuSaarathi registration and Telugu voice calls.</span>
                </label>
                <Button type="submit" className="w-full">Register Farmer</Button>
              </form>
            </Card>
          )}

          {tab === 'farmers' && (
            <Card className="overflow-x-auto p-0">
              <table className="w-full min-w-[560px] text-left text-sm">
                <thead className="border-b border-sage-light bg-canvas text-xs uppercase text-slate-500 dark:border-emerald-900 dark:bg-[#0e1714]">
                  <tr><th className="px-4 py-3">Name</th><th className="px-4 py-3">Phone</th><th className="px-4 py-3">Location</th><th className="px-4 py-3">Consent</th></tr>
                </thead>
                <tbody>
                  {farmers.map((f) => (
                    <tr key={f.id} className="border-b border-sage-light/40 last:border-0 dark:border-emerald-900/40">
                      <td className="px-4 py-3 font-bold">{f.full_name}</td>
                      <td className="px-4 py-3">{f.phone}</td>
                      <td className="px-4 py-3">{f.village}, {f.district}</td>
                      <td className="px-4 py-3"><StatusBadge status={f.consent_status ? 'CONFIRMED' : 'PENDING'} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </Card>
          )}

          {tab === 'lots' && (
            <div className="grid gap-4 md:grid-cols-2">
              {lots.map((l) => (
                <Card key={l.id}>
                  <div className="flex justify-between gap-2">
                    <div><h3 className="font-bold">{l.crop_name_en} — {l.variety_name}</h3><p className="text-xs text-slate-500">{l.farmer_name} • {l.village}</p></div>
                    <StatusBadge status={l.status} />
                  </div>
                  <p className="mt-2 text-xs">Qty: <strong>{formatKg(l.quantity_kg)}</strong> • Quality: {l.declared_quality}</p>
                </Card>
              ))}
            </div>
          )}

          {tab === 'deals' && (
            <div className="space-y-3">
              {deals.map((d) => (
                <Card key={d.id} className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <span className="font-bold text-forest">{d.deal_token_code}</span>
                    <p className="text-xs text-slate-500">{d.farmer_name} → {d.buyer_name} • {formatKg(d.agreed_quantity_kg)}</p>
                  </div>
                  <StatusBadge status={d.status} />
                </Card>
              ))}
            </div>
          )}
        </>
      )}
    </DashboardLayout>
  );
};
