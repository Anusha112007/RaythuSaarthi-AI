import React, { useEffect, useMemo, useState } from 'react';
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { AlertTriangle, TrendingUp } from 'lucide-react';
import { PublicNavbar } from '../components/PublicNavbar';
import { Card, SkeletonRow } from '../components/UI';
import { apiFetch, formatINR } from '../services/api';

interface PriceRec {
  id: string;
  crop_name: string;
  variety: string;
  market_name: string;
  district: string;
  state: string;
  min_price_per_kg: number;
  max_price_per_kg: number;
  modal_price_per_kg: number;
  observation_date: string;
  data_source: string;
  is_sample_data: boolean;
}

export const MarketPricesPage: React.FC = () => {
  const [data, setData] = useState<{ is_sample_data: boolean; source_label: string; last_updated: string; records: PriceRec[] } | null>(null);
  const [loading, setLoading] = useState(true);
  const [cropFilter, setCropFilter] = useState('Red Chilli');
  const [varietyFilter, setVarietyFilter] = useState('Teja (S17)');

  useEffect(() => {
    setLoading(true);
    apiFetch('/api/market-prices')
      .then((res) => setData(res))
      .finally(() => setLoading(false));
  }, []);

  const crops = useMemo(() => Array.from(new Set(data?.records.map((r) => r.crop_name) || [])), [data]);
  const varieties = useMemo(
    () => Array.from(new Set((data?.records || []).filter((r) => !cropFilter || r.crop_name === cropFilter).map((r) => r.variety))),
    [data, cropFilter]
  );

  useEffect(() => {
    if (varieties.length && !varieties.includes(varietyFilter)) {
      setVarietyFilter(varieties[0]);
    }
  }, [varieties, varietyFilter]);

  const series = useMemo(
    () => (data?.records || []).filter((r) => r.crop_name === cropFilter && (!varietyFilter || r.variety === varietyFilter)),
    [data, cropFilter, varietyFilter]
  );
  const latest = series[series.length - 1];

  return (
    <div className="min-h-screen bg-canvas dark:bg-[#0e1714]">
      <PublicNavbar />
      <main className="mx-auto max-w-7xl px-4 py-10 sm:px-6 lg:px-8">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <h1 className="text-3xl font-extrabold text-charcoal dark:text-white">Market Price Intelligence</h1>
            <p className="mt-1 text-sm text-slate-600 dark:text-slate-300">
              Indicative min, max, and modal mandi prices per kilogram.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <select
              value={cropFilter}
              onChange={(e) => setCropFilter(e.target.value)}
              className="rounded-xl border border-sage-light bg-white px-3.5 py-2 text-sm font-semibold dark:border-emerald-800 dark:bg-[#13201b]"
            >
              {crops.map((c) => <option key={c} value={c}>{c}</option>)}
            </select>
            <select
              value={varietyFilter}
              onChange={(e) => setVarietyFilter(e.target.value)}
              className="rounded-xl border border-sage-light bg-white px-3.5 py-2 text-sm font-semibold dark:border-emerald-800 dark:bg-[#13201b]"
            >
              {varieties.map((v) => <option key={v} value={v}>{v}</option>)}
            </select>
          </div>
        </div>

        {data?.is_sample_data && (
          <div className="mt-5 flex items-start gap-3 rounded-2xl border border-amber-300 bg-amber-50 p-4 text-xs text-amber-900 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-200">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
            <div>
              <p className="font-bold">{data.source_label}</p>
              <p className="mt-0.5">Last dataset refresh: {new Date(data.last_updated).toLocaleString()}. Do not treat sample figures as live trading quotes.</p>
            </div>
          </div>
        )}

        {loading ? (
          <div className="mt-6"><SkeletonRow count={4} /></div>
        ) : (
          <>
            {latest && (
              <div className="mt-6 grid gap-4 sm:grid-cols-3">
                <Card><p className="text-xs font-bold uppercase text-slate-500">Min Price / kg</p><p className="mt-1 text-2xl font-extrabold tabular-nums">{formatINR(latest.min_price_per_kg)}</p><p className="text-xs text-slate-500">{latest.market_name}</p></Card>
                <Card className="border-forest/50 bg-forest-soft/60 dark:bg-emerald-950/40"><p className="text-xs font-bold uppercase text-forest dark:text-emerald-300">Modal Price / kg</p><p className="mt-1 text-2xl font-extrabold text-forest tabular-nums dark:text-emerald-300">{formatINR(latest.modal_price_per_kg)}</p><p className="text-xs text-slate-600 dark:text-slate-300">{latest.observation_date}</p></Card>
                <Card><p className="text-xs font-bold uppercase text-slate-500">Max Price / kg</p><p className="mt-1 text-2xl font-extrabold tabular-nums">{formatINR(latest.max_price_per_kg)}</p><p className="text-xs text-slate-500">{latest.district}, {latest.state}</p></Card>
              </div>
            )}

            <Card className="mt-6">
              <div className="mb-4 flex items-center gap-2">
                <TrendingUp className="h-5 w-5 text-forest" />
                <h2 className="text-base font-bold text-charcoal dark:text-white">14-Day Price Trend — {cropFilter} ({varietyFilter})</h2>
              </div>
              <div className="h-72 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={series}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#d5e2d8" />
                    <XAxis dataKey="observation_date" tick={{ fontSize: 11 }} />
                    <YAxis domain={['auto', 'auto']} tick={{ fontSize: 11 }} />
                    <Tooltip formatter={(val: any) => formatINR(val)} />
                    <Area type="monotone" dataKey="max_price_per_kg" stroke="#D97706" fill="#fef3c7" name="Max/kg" />
                    <Area type="monotone" dataKey="modal_price_per_kg" stroke="#166534" fill="#dcfce7" name="Modal/kg" strokeWidth={2.5} />
                    <Area type="monotone" dataKey="min_price_per_kg" stroke="#84A98C" fill="#f0fdf4" name="Min/kg" />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </Card>

            <Card className="mt-6 overflow-x-auto p-0">
              <table className="w-full min-w-[640px] text-left text-sm">
                <thead className="border-b border-sage-light bg-canvas text-xs uppercase text-slate-500 dark:border-emerald-900 dark:bg-[#0e1714]">
                  <tr>
                    <th className="px-4 py-3">Date</th>
                    <th className="px-4 py-3">Market</th>
                    <th className="px-4 py-3">District</th>
                    <th className="px-4 py-3 text-right">Min/kg</th>
                    <th className="px-4 py-3 text-right">Modal/kg</th>
                    <th className="px-4 py-3 text-right">Max/kg</th>
                    <th className="px-4 py-3">Source</th>
                  </tr>
                </thead>
                <tbody>
                  {[...series].reverse().map((r) => (
                    <tr key={r.id} className="border-b border-sage-light/40 last:border-0 dark:border-emerald-900/40">
                      <td className="px-4 py-3 font-medium">{r.observation_date}</td>
                      <td className="px-4 py-3">{r.market_name}</td>
                      <td className="px-4 py-3">{r.district}</td>
                      <td className="px-4 py-3 text-right tabular-nums">{formatINR(r.min_price_per_kg)}</td>
                      <td className="px-4 py-3 text-right font-bold text-forest tabular-nums dark:text-emerald-300">{formatINR(r.modal_price_per_kg)}</td>
                      <td className="px-4 py-3 text-right tabular-nums">{formatINR(r.max_price_per_kg)}</td>
                      <td className="px-4 py-3 text-xs text-amberwarm">{r.is_sample_data ? 'Sample Data' : r.data_source}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </Card>
          </>
        )}
      </main>
    </div>
  );
};
