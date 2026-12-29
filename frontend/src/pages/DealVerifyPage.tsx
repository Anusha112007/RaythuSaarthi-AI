import React, { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { ShieldCheck, AlertTriangle } from 'lucide-react';
import { PublicNavbar } from '../components/PublicNavbar';
import { Card, StatusBadge, SkeletonRow } from '../components/UI';
import { apiFetch, formatINR, formatKg } from '../services/api';

export const DealVerifyPage: React.FC = () => {
  const { tokenCode } = useParams();
  const [data, setData] = useState<any>(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    apiFetch(`/api/deals/verify/${tokenCode}`)
      .then(setData)
      .catch((e: any) => setError(e.message || 'Deal token not found'))
      .finally(() => setLoading(false));
  }, [tokenCode]);

  return (
    <div className="min-h-screen bg-canvas dark:bg-[#0e1714]">
      <PublicNavbar />
      <main className="mx-auto max-w-2xl px-4 py-12">
        {loading ? (
          <SkeletonRow count={4} />
        ) : error ? (
          <Card className="p-8 text-center">
            <AlertTriangle className="mx-auto h-10 w-10 text-red-600" />
            <h1 className="mt-3 text-xl font-bold">Token Verification Failed</h1>
            <p className="mt-1 text-sm text-slate-500">{error}</p>
            <Link to="/" className="mt-4 inline-block text-sm font-bold text-forest hover:underline">Return home</Link>
          </Card>
        ) : (
          <Card className="p-6">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-sage-light pb-4 dark:border-emerald-900">
              <div className="flex items-center gap-2.5">
                <ShieldCheck className="h-7 w-7 text-forest" />
                <div>
                  <p className="text-xs font-bold uppercase text-forest">Conditional Deal Token</p>
                  <h1 className="text-xl font-extrabold">{data.deal_token_code}</h1>
                </div>
              </div>
              <StatusBadge status={data.status} />
            </div>

            <div className="mt-4 rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-200">
              {data.disclaimer}
            </div>

            <div className="mt-5 grid gap-4 sm:grid-cols-2 text-sm">
              <div className="rounded-xl bg-canvas p-3 dark:bg-[#0e1714]">
                <p className="text-[11px] font-bold uppercase text-slate-500">Seller (Masked)</p>
                <p className="mt-1 font-bold">{data.farmer.name}</p>
                <p className="text-xs text-slate-500">{data.farmer.village}, {data.farmer.district} • {data.farmer.phone_masked}</p>
              </div>
              <div className="rounded-xl bg-canvas p-3 dark:bg-[#0e1714]">
                <p className="text-[11px] font-bold uppercase text-slate-500">Verified Buyer</p>
                <p className="mt-1 font-bold">{data.buyer.business_name}</p>
                <p className="text-xs text-slate-500">{data.buyer.city} • Reliability {data.buyer.reliability_score}/100</p>
              </div>
            </div>

            <dl className="mt-5 space-y-2 text-sm">
              <div className="flex justify-between"><dt className="text-slate-500">Produce</dt><dd className="font-bold">{data.produce.crop} — {data.produce.variety}</dd></div>
              <div className="flex justify-between"><dt className="text-slate-500">Confirmed Quantity</dt><dd className="font-bold tabular-nums">{formatKg(data.produce.confirmed_quantity_kg)}</dd></div>
              <div className="flex justify-between"><dt className="text-slate-500">Gross Amount</dt><dd className="tabular-nums">{formatINR(data.financials.gross_amount)}</dd></div>
              <div className="flex justify-between"><dt className="text-slate-500">Deductions</dt><dd className="tabular-nums text-red-600">− {formatINR(data.financials.transport_deduction + data.financials.other_deductions)}</dd></div>
              <div className="flex justify-between border-t border-sage-light pt-2 text-base font-extrabold text-forest dark:border-emerald-900 dark:text-emerald-300">
                <dt>Expected Net Amount</dt>
                <dd className="tabular-nums">{formatINR(data.financials.expected_net_amount)}</dd>
              </div>
            </dl>
            {data.qr_data_url && (
              <div className="mt-5 flex justify-center">
                <img src={data.qr_data_url} alt="Deal token QR code" className="h-32 w-32 rounded-xl border border-sage-light p-1 bg-white" />
              </div>
            )}
          </Card>
        )}
      </main>
    </div>
  );
};
