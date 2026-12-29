import React, { useCallback, useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Check, Clock, ExternalLink, PhoneCall, PhoneIncoming, PhoneOff, X } from 'lucide-react';
import { Button, Card, StatusBadge } from './UI';
import { useApp } from '../contexts/AppContext';
import { apiFetch, formatINR, formatKg } from '../services/api';
import { CallRequest } from '../types';

interface Props {
  role: 'farmer' | 'fpo' | 'buyer' | 'admin';
  title?: string;
}

export const CallRequestsPanel: React.FC<Props> = ({ role, title = '3-Way Voice Call Requests' }) => {
  const navigate = useNavigate();
  const { lastWsEvent, wsReconnectCount, pushToast } = useApp();
  const [requests, setRequests] = useState<CallRequest[]>([]);
  const [busyId, setBusyId] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const data = await apiFetch<{ call_requests: CallRequest[] }>('/api/call-requests');
      const all = data.call_requests || [];
      // Defense-in-depth: member farmers must NEVER see or connect to FPO ↔ Buyer calls!
      const filtered =
        role === 'farmer'
          ? all.filter((r) => r.seller_type !== 'FPO' && r.initiated_by_role !== 'fpo' && !r.fpo_id)
          : all;
      setRequests(filtered);
    } catch {
      // ignore unauthenticated view
    }
  }, [role]);

  useEffect(() => {
    load();
  }, [load, lastWsEvent?.ts, wsReconnectCount]);

  const respond = async (reqId: string, action: 'accept' | 'reject' | 'postpone') => {
    setBusyId(reqId);
    try {
      const res = await apiFetch<{ call_request: CallRequest; conference?: { id: string; conference_code: string } | null }>(
        `/api/call-requests/${reqId}/respond`,
        {
          method: 'POST',
          body: JSON.stringify({
            action,
            conference_mode: 'single_laptop_demo',
            language: 'te',
          }),
        }
      );
      if (action === 'accept' && res.conference?.id) {
        pushToast(`Conference room ${res.conference.conference_code} ready!`, 'success');
        await load();
        navigate(`/conference/${res.conference.id}`);
      } else {
        pushToast(`Call request marked ${action}ed.`, 'info');
        await load();
      }
    } catch (e: any) {
      pushToast(e.message || `Could not ${action} call request`, 'error');
    } finally {
      setBusyId(null);
    }
  };

  if (requests.length === 0) return null;

  return (
    <Card className="border-purple-200 dark:border-purple-900/60">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <PhoneIncoming className="h-4 w-4 text-purple-700 dark:text-purple-400" />
          <h2 className="text-base font-extrabold">{title}</h2>
          <span className="rounded-full bg-purple-100 px-2 py-0.5 text-[10px] font-bold text-purple-800 dark:bg-purple-950 dark:text-purple-300">
            {requests.filter((r) => r.status === 'pending').length} pending
          </span>
        </div>
        <Button size="sm" variant="ghost" onClick={load}>Refresh</Button>
      </div>

      <div className="mt-3 space-y-2.5">
        {requests.slice(0, 6).map((cr) => {
          const isIncoming = cr.initiated_by_role !== role && cr.status === 'pending';
          const isFpo = cr.seller_type === 'FPO';
          return (
            <div
              key={cr.id}
              className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-sage-light/70 bg-canvas p-3 text-xs dark:border-emerald-900 dark:bg-[#0e1714]"
            >
              <div className="min-w-0">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono font-bold text-purple-700 dark:text-purple-300">{cr.request_code}</span>
                  {isFpo && (
                    <span className="rounded-full bg-emerald-700 px-2 py-0.5 text-[10px] font-bold uppercase text-white">
                      FPO Collective
                    </span>
                  )}
                  <StatusBadge status={cr.status} />
                  {cr.auction_code && <span className="font-mono text-[10px] text-slate-500">{cr.auction_code}</span>}
                </div>
                <p className="mt-1 font-bold text-[#12261e] dark:text-white">
                  {role === 'farmer' || role === 'fpo'
                    ? `Buyer: ${cr.buyer_name}`
                    : role === 'buyer'
                    ? `${isFpo ? 'FPO' : 'Farmer'}: ${isFpo ? (cr.fpo_name || cr.farmer_name) : cr.farmer_name}`
                    : `${isFpo ? (cr.fpo_name || cr.farmer_name) : cr.farmer_name} ↔ ${cr.buyer_name}`}
                  {cr.variety_name ? ` • ${cr.variety_name}` : ''}
                  {cr.quantity_kg ? ` (${formatKg(cr.quantity_kg)})` : ''}
                  {cr.offered_price_per_kg ? ` • ${formatINR(cr.offered_price_per_kg)}/kg` : ''}
                </p>
                <p className="text-[11px] text-slate-500">
                  Initiated by {cr.initiated_by_role.toUpperCase()}
                  {cr.note ? ` — "${cr.note}"` : ''}
                </p>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                {cr.status === 'accepted' && cr.conference_id ? (
                  <Link to={`/conference/${cr.conference_id}`}>
                    <Button size="sm">
                      <PhoneCall className="h-3.5 w-3.5" /> Open 3-Way Conference <ExternalLink className="h-3 w-3" />
                    </Button>
                  </Link>
                ) : isIncoming || (role === 'admin' && cr.status === 'pending') ? (
                  <>
                    <Button size="sm" disabled={busyId === cr.id} onClick={() => respond(cr.id, 'accept')}>
                      <Check className="h-3.5 w-3.5" /> Accept &amp; Open Room
                    </Button>
                    <Button size="sm" variant="outline" disabled={busyId === cr.id} onClick={() => respond(cr.id, 'postpone')}>
                      <Clock className="h-3.5 w-3.5" /> Postpone
                    </Button>
                    <Button size="sm" variant="danger" disabled={busyId === cr.id} onClick={() => respond(cr.id, 'reject')}>
                      <X className="h-3.5 w-3.5" /> Reject
                    </Button>
                  </>
                ) : cr.status === 'pending' ? (
                  <span className="inline-flex items-center gap-1 rounded-lg bg-amber-50 px-2.5 py-1 text-[11px] font-semibold text-amber-800 dark:bg-amber-950/40 dark:text-amber-300">
                    <Clock className="h-3.5 w-3.5" /> Waiting for {cr.initiated_by_role === 'buyer' ? (isFpo ? 'FPO' : 'Farmer') : 'Buyer'}
                  </span>
                ) : (
                  <span className="inline-flex items-center gap-1 text-[11px] text-slate-500">
                    <PhoneOff className="h-3.5 w-3.5" /> {cr.status}
                  </span>
                )}
              </div>
            </div>
          );
        })}
      </div>
    </Card>
  );
};
