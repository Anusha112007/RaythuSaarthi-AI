import React, { useCallback, useEffect, useState } from 'react';
import {
  AlertCircle,
  BadgeCheck,
  Clock,
  FileText,
  ShieldAlert,
  Upload,
  XCircle,
} from 'lucide-react';
import { Button, Card } from './UI';
import { AgriculturalIllustration } from './AgriculturalIllustration';
import { useApp } from '../contexts/AppContext';
import { apiFetch, API_BASE, getToken } from '../services/api';

export function verificationMeta(status?: string, role?: 'farmer' | 'buyer') {
  const s = (status || 'NOT_SUBMITTED').toUpperCase();
  if (s === 'VERIFIED' || s === 'APPROVED') {
    return {
      label: role === 'farmer' ? 'Verified Farmer' : role === 'buyer' ? 'Verified Buyer' : 'Verified',
      cls: 'bg-emerald-100 text-emerald-800 border-emerald-200 dark:bg-emerald-950/60 dark:text-emerald-300 dark:border-emerald-800',
      Icon: BadgeCheck,
    };
  }
  if (s === 'UNDER_REVIEW') {
    return {
      label: 'Under Review',
      cls: 'bg-blue-100 text-blue-800 border-blue-200 dark:bg-blue-950/60 dark:text-blue-300 dark:border-blue-800',
      Icon: Clock,
    };
  }
  if (s === 'PENDING_VERIFICATION' || s === 'PENDING') {
    return {
      label: 'Verification Pending',
      cls: 'bg-amber-100 text-amber-900 border-amber-200 dark:bg-amber-950/60 dark:text-amber-300 dark:border-amber-800',
      Icon: Clock,
    };
  }
  if (s === 'ADDITIONAL_INFORMATION_REQUIRED') {
    return {
      label: 'Additional Info Required',
      cls: 'bg-orange-100 text-orange-900 border-orange-200 dark:bg-orange-950/60 dark:text-orange-300 dark:border-orange-800',
      Icon: AlertCircle,
    };
  }
  if (s === 'REJECTED') {
    return {
      label: 'Verification Rejected',
      cls: 'bg-red-100 text-red-800 border-red-200 dark:bg-red-950/60 dark:text-red-300 dark:border-red-800',
      Icon: XCircle,
    };
  }
  if (s === 'SUSPENDED') {
    return {
      label: 'Account Suspended',
      cls: 'bg-red-200 text-red-900 border-red-300 dark:bg-red-950 dark:text-red-200 dark:border-red-800',
      Icon: ShieldAlert,
    };
  }
  return {
    label: 'Not Submitted',
    cls: 'bg-slate-100 text-slate-700 border-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:border-slate-700',
    Icon: AlertCircle,
  };
}

export const VerificationBadge: React.FC<{ status?: string; role?: 'farmer' | 'buyer' }> = ({ status, role }) => {
  const { label, cls, Icon } = verificationMeta(status, role);
  return (
    <span className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-[10px] font-bold uppercase tracking-wide ${cls}`}>
      <Icon className="h-3 w-3" /> {label}
    </span>
  );
};

export async function openPrivateDocument(docId: string, filename?: string): Promise<void> {
  const token = getToken();
  const res = await fetch(`${API_BASE}/api/verification/documents/${docId}`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  if (!res.ok) {
    let msg = `Access denied (${res.status})`;
    try {
      const d = await res.json();
      if (d.detail) msg = d.detail;
    } catch {
      // ignore
    }
    throw new Error(msg);
  }
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const w = window.open(url, '_blank', 'noopener,noreferrer');
  if (!w) {
    const a = document.createElement('a');
    a.href = url;
    a.download = filename || 'verification-document';
    document.body.appendChild(a);
    a.click();
    a.remove();
  }
  window.setTimeout(() => URL.revokeObjectURL(url), 60000);
}

export const VerificationStatusPanel: React.FC<{ role: 'farmer' | 'buyer'; onStatusChange?: () => void }> = ({
  role,
  onStatusChange,
}) => {
  const { pushToast, lastWsEvent } = useApp();
  const [data, setData] = useState<any>(null);
  const [fpoList, setFpoList] = useState<Array<{ id: string; fpo_name: string; district: string }>>([]);
  const [openForm, setOpenForm] = useState(false);
  const [busy, setBusy] = useState(false);

  // Farmer fields
  const [fpoId, setFpoId] = useState('');
  const [farmerCategory, setFarmerCategory] = useState('owner_cultivator');
  const [cropsText, setCropsText] = useState('');
  const [areaAcres, setAreaAcres] = useState('');
  const [isDemo, setIsDemo] = useState(false);

  // Buyer fields
  const [gstin, setGstin] = useState('');
  const [legalName, setLegalName] = useState('');
  const [address, setAddress] = useState('');
  const [gstCheck, setGstCheck] = useState<any>(null);

  // Upload state
  const [docType, setDocType] = useState(role === 'farmer' ? 'PATTADAR_PASSBOOK' : 'GST_CERTIFICATE');
  const [docFile, setDocFile] = useState<File | null>(null);
  const [docIsDemo, setDocIsDemo] = useState(false);

  const endpoint = role === 'farmer' ? '/api/verification/farmer/me' : '/api/verification/buyer/me';

  const load = useCallback(async () => {
    try {
      const res = await apiFetch(endpoint);
      setData(res);
      if (role === 'farmer' && res.application) {
        setFpoId(res.application.assigned_fpo_id || '');
        setFarmerCategory(res.application.farmer_category || 'owner_cultivator');
        setCropsText((res.application.crops_cultivated || []).join(', '));
        setAreaAcres(res.application.cultivated_area_acres ? String(res.application.cultivated_area_acres) : '');
      }
      if (role === 'buyer' && res.application) {
        setGstin(res.application.gstin || '');
        setLegalName(res.application.legal_business_name || '');
        setAddress(res.application.business_address || '');
      }
    } catch {
      // ignore
    }
  }, [endpoint, role]);

  useEffect(() => {
    load();
    if (role === 'farmer') {
      apiFetch<Array<{ id: string; fpo_name: string; district: string }>>('/api/fpo-coordinators/public', { cache: 'no-store' })
        .then(setFpoList)
        .catch(() => {});
    }
  }, [load, role, lastWsEvent?.ts]);

  if (!data) return null;

  const status = (data.verification_status || 'NOT_SUBMITTED').toUpperCase();
  const app = data.application;
  const isVerified = status === 'VERIFIED' || status === 'APPROVED';

  const submitFarmer = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!fpoId) {
      pushToast('Please select a registered FPO officer.', 'error');
      return;
    }
    setBusy(true);
    try {
      await apiFetch('/api/verification/farmer/submit', {
        method: 'POST',
        body: JSON.stringify({
          fpo_id: fpoId,
          farmer_category: farmerCategory,
          crops_cultivated: cropsText.split(',').map((s) => s.trim()).filter(Boolean),
          cultivated_area_acres: areaAcres ? Number(areaAcres) : null,
          is_demo_application: isDemo,
        }),
      });
      pushToast('Farmer verification application submitted to your selected FPO officer!', 'success');
      setOpenForm(false);
      await load();
      onStatusChange?.();
    } catch (err: any) {
      pushToast(err.message || 'Submission failed', 'error');
    } finally {
      setBusy(false);
    }
  };

  const validateGstinNow = async () => {
    try {
      const res = await apiFetch('/api/verification/buyer/validate-gstin', {
        method: 'POST',
        body: JSON.stringify({ gstin }),
      });
      setGstCheck(res);
    } catch (err: any) {
      pushToast(err.message, 'error');
    }
  };

  const submitBuyer = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      await apiFetch('/api/verification/buyer/submit', {
        method: 'POST',
        body: JSON.stringify({
          gstin,
          legal_business_name: legalName,
          business_address: address,
          business_category: 'gst_registered_commercial',
          is_demo_application: isDemo,
        }),
      });
      pushToast('GST verification application submitted for administrator review!', 'success');
      setOpenForm(false);
      await load();
      onStatusChange?.();
    } catch (err: any) {
      pushToast(err.message || 'Submission failed', 'error');
    } finally {
      setBusy(false);
    }
  };

  const uploadDoc = async () => {
    if (!docFile) {
      pushToast('Choose a PDF, JPG, or PNG file first.', 'error');
      return;
    }
    setBusy(true);
    try {
      const fd = new FormData();
      fd.append('document_type', docType);
      fd.append('is_demo_document', String(docIsDemo));
      fd.append('file', docFile);
      const token = getToken();
      const res = await fetch(`${API_BASE}/api/verification/${role}/documents`, {
        method: 'POST',
        headers: token ? { Authorization: `Bearer ${token}` } : {},
        body: fd,
      });
      const body = await res.json();
      if (!res.ok) throw new Error(body.detail || 'Upload failed');
      pushToast('Document uploaded securely (awaiting reviewer check).', 'success');
      setDocFile(null);
      await load();
    } catch (err: any) {
      pushToast(err.message || 'Upload failed', 'error');
    } finally {
      setBusy(false);
    }
  };

  const bannerMessage = isVerified
    ? role === 'farmer'
      ? 'Verified Farmer — Verified by your authorised FPO officer.'
      : 'Verified Buyer — Business registration reviewed.'
    : status === 'PENDING_VERIFICATION' || status === 'PENDING'
    ? role === 'farmer'
      ? 'Your farmer verification application has been submitted to your selected FPO officer. Marketplace access will be enabled after approval.'
      : 'Your GST registration certificate and business details are under review. You will be able to participate in marketplace transactions after approval.'
    : status === 'UNDER_REVIEW'
    ? 'Your application is currently under active review.'
    : status === 'ADDITIONAL_INFORMATION_REQUIRED'
    ? `Additional information required: ${app?.decision_reason || data.verification_notes || 'Please upload requested evidence and resubmit.'}`
    : status === 'REJECTED'
    ? `Verification rejected: ${app?.decision_reason || data.verification_notes || 'Please correct your details and resubmit.'}`
    : status === 'SUSPENDED'
    ? `Account suspended: ${app?.decision_reason || data.verification_notes || 'Please contact platform support.'}`
    : role === 'farmer'
    ? 'Submit your farming details & supporting evidence to an FPO officer to unlock selling, proposals & bidding.'
    : 'Submit your GSTIN and GST registration certificate for administrator review to unlock recommendations & bidding.';

  return (
    <Card
      className={
        isVerified
          ? 'border-emerald-300 bg-emerald-50/40 dark:border-emerald-800 dark:bg-emerald-950/20'
          : status === 'REJECTED' || status === 'SUSPENDED'
          ? 'border-red-300 bg-red-50/40 dark:border-red-900 dark:bg-red-950/20'
          : 'border-amber-300 bg-amber-50/40 dark:border-amber-800 dark:bg-amber-950/20'
      }
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex min-w-0 flex-1 items-start gap-3">
          <AgriculturalIllustration
            name={role === 'farmer' ? 'verified_document' : 'gst_document'}
            className="hidden h-14 w-16 shrink-0 sm:block"
            label={role === 'farmer' ? 'Farmer verification document' : 'GST business certificate'}
          />
          <div className="space-y-1">
            <div className="flex flex-wrap items-center gap-2">
              <VerificationBadge status={status} role={role} />
              {app?.request_code && <span className="font-mono text-[11px] font-bold text-[#5F705D]">{app.request_code}</span>}
              {app?.is_demo_application && (
                <span className="rounded-full bg-[#FDEEE5] px-2 py-0.5 text-[10px] font-bold text-[#C46838]">
                  DEMO APPLICATION
                </span>
              )}
            </div>
            <p className="text-xs font-semibold text-[#283B2A] dark:text-slate-100">{bannerMessage}</p>
            {role === 'farmer' && app?.assigned_fpo_name && (
              <p className="text-[11px] text-[#5F705D]">Assigned FPO: <strong>{app.assigned_fpo_name}</strong></p>
            )}
            {role === 'buyer' && app?.gstin && (
              <p className="text-[11px] text-[#5F705D]">
                GSTIN: <strong className="font-mono">{app.gstin}</strong> • Format: {app.gstin_format_valid ? 'Valid' : 'Invalid'} • Checksum: {app.gstin_checksum_valid ? 'Valid' : 'Mismatch'} • Official Check: <strong>{app.official_gst_status || 'NOT_CHECKED'}</strong>
              </p>
            )}
          </div>
        </div>
        {!isVerified && status !== 'SUSPENDED' && (
          <Button size="sm" variant="outline" onClick={() => setOpenForm((v) => !v)}>
            {openForm ? 'Hide Form' : app ? 'Update / Upload Docs' : 'Submit Verification'}
          </Button>
        )}
      </div>

      {/* Uploaded private documents list */}
      {(app?.documents || []).length > 0 && (
        <div className="mt-3 flex flex-wrap gap-2 border-t border-sage-light/60 pt-3 text-[11px]">
          {app.documents.map((d: any) => (
            <button
              key={d.id}
              type="button"
              onClick={() => openPrivateDocument(d.id, d.original_filename).catch((e) => pushToast(e.message, 'error'))}
              className="inline-flex items-center gap-1.5 rounded-lg border border-sage-light bg-white px-2.5 py-1 font-semibold hover:border-forest dark:bg-[#0e1714]"
            >
              <FileText className="h-3.5 w-3.5 text-forest" />
              {d.document_type} ({d.review_status})
              {d.is_demo_document && <span className="text-purple-700">[DEMO]</span>}
            </button>
          ))}
        </div>
      )}

      {openForm && (
        <div className="mt-4 space-y-4 border-t border-sage-light/70 pt-4 text-xs">
          {role === 'farmer' ? (
            <form onSubmit={submitFarmer} className="grid gap-3 sm:grid-cols-2">
              <label>
                <span className="font-bold text-slate-600">Select FPO Officer *</span>
                <select required value={fpoId} onChange={(e) => setFpoId(e.target.value)} className="mt-1 w-full rounded-lg border border-sage-light bg-white px-2.5 py-2 dark:bg-[#0e1714]">
                  <option value="">— Select Registered FPO —</option>
                  {fpoList.map((f) => <option key={f.id} value={f.id}>{f.fpo_name} — {f.district}</option>)}
                </select>
              </label>
              <label>
                <span className="font-bold text-slate-600">Farmer Category</span>
                <select value={farmerCategory} onChange={(e) => setFarmerCategory(e.target.value)} className="mt-1 w-full rounded-lg border border-sage-light bg-white px-2.5 py-2 dark:bg-[#0e1714]">
                  <option value="owner_cultivator">Owner Cultivator</option>
                  <option value="tenant_farmer">Tenant Farmer (No Land Ownership Required)</option>
                  <option value="sharecropper">Sharecropper</option>
                  <option value="other">Other Genuine Cultivator</option>
                </select>
              </label>
              <label>
                <span className="font-bold text-slate-600">Crops Cultivated (comma-separated)</span>
                <input value={cropsText} onChange={(e) => setCropsText(e.target.value)} placeholder="Red Chilli, Cotton, Paddy" className="mt-1 w-full rounded-lg border border-sage-light bg-white px-2.5 py-2 dark:bg-[#0e1714]" />
              </label>
              <label>
                <span className="font-bold text-slate-600">Approximate Area (Acres)</span>
                <input type="number" step="0.1" value={areaAcres} onChange={(e) => setAreaAcres(e.target.value)} placeholder="3.5" className="mt-1 w-full rounded-lg border border-sage-light bg-white px-2.5 py-2 dark:bg-[#0e1714]" />
              </label>
              <label className="flex items-center gap-2 sm:col-span-2">
                <input type="checkbox" checked={isDemo} onChange={(e) => setIsDemo(e.target.checked)} className="accent-forest" />
                <span>Mark as <strong>DEMO APPLICATION</strong> (hackathon testing only — not real identity verification)</span>
              </label>
              <div className="sm:col-span-2">
                <Button type="submit" size="sm" disabled={busy}>{busy ? 'Submitting...' : 'Submit / Resubmit Farmer Verification'}</Button>
              </div>
            </form>
          ) : (
            <form onSubmit={submitBuyer} className="grid gap-3 sm:grid-cols-2">
              <label>
                <span className="font-bold text-slate-600">GSTIN (15 characters) *</span>
                <div className="mt-1 flex gap-1.5">
                  <input required value={gstin} onChange={(e) => setGstin(e.target.value.toUpperCase())} placeholder="37ABCDE1234F1Z5" className="w-full rounded-lg border border-sage-light bg-white px-2.5 py-2 font-mono dark:bg-[#0e1714]" />
                  <Button type="button" size="sm" variant="outline" onClick={validateGstinNow}>Validate</Button>
                </div>
              </label>
              <label>
                <span className="font-bold text-slate-600">Legal Business Name</span>
                <input value={legalName} onChange={(e) => setLegalName(e.target.value)} placeholder="As on GST Certificate" className="mt-1 w-full rounded-lg border border-sage-light bg-white px-2.5 py-2 dark:bg-[#0e1714]" />
              </label>
              <label className="sm:col-span-2">
                <span className="font-bold text-slate-600">Registered Business Address</span>
                <input value={address} onChange={(e) => setAddress(e.target.value)} placeholder="Door No, Street, City, State, PIN" className="mt-1 w-full rounded-lg border border-sage-light bg-white px-2.5 py-2 dark:bg-[#0e1714]" />
              </label>
              {gstCheck && (
                <div className={`rounded-lg border p-2 sm:col-span-2 text-[11px] ${gstCheck.format_valid && gstCheck.checksum_valid && !gstCheck.duplicate_found ? 'border-emerald-200 bg-emerald-50 text-emerald-900' : 'border-amber-200 bg-amber-50 text-amber-900'}`}>
                  Format: <strong>{gstCheck.format_valid ? 'Valid' : 'Invalid'}</strong> • Checksum: <strong>{gstCheck.checksum_valid ? 'Valid' : 'Invalid'}</strong> • Official GST Check: <strong>Not Yet Checked</strong>. {gstCheck.errors?.join(' ')}
                </div>
              )}
              <label className="flex items-center gap-2 sm:col-span-2">
                <input type="checkbox" checked={isDemo} onChange={(e) => setIsDemo(e.target.checked)} className="accent-forest" />
                <span>Mark as <strong>DEMO APPLICATION</strong> (allows synthetic GSTIN for testing — NOT official verification)</span>
              </label>
              <div className="sm:col-span-2">
                <Button type="submit" size="sm" disabled={busy}>{busy ? 'Submitting...' : 'Submit / Resubmit GST Verification'}</Button>
              </div>
            </form>
          )}

          {app && (
            <div className="flex flex-wrap items-center gap-2 border-t border-sage-light/60 pt-3">
              <select value={docType} onChange={(e) => setDocType(e.target.value)} className="rounded-lg border border-sage-light bg-white px-2.5 py-1.5 text-xs dark:bg-[#0e1714]">
                {role === 'farmer' ? (
                  <>
                    <option value="PATTADAR_PASSBOOK">Pattadar Passbook / Land Record</option>
                    <option value="TENANCY_LEASE">Tenancy / Lease Record</option>
                    <option value="CULTIVATION_RECORD">Cultivation Record</option>
                    <option value="FPO_MEMBERSHIP_DOC">FPO Membership Document</option>
                    <option value="OTHER_FARMING_EVIDENCE">Other Farming Evidence</option>
                  </>
                ) : (
                  <option value="GST_CERTIFICATE">GST Registration Certificate</option>
                )}
              </select>
              <input type="file" accept=".pdf,.jpg,.jpeg,.png" onChange={(e) => setDocFile(e.target.files?.[0] || null)} className="text-[11px]" />
              <label className="flex items-center gap-1 text-[11px]">
                <input type="checkbox" checked={docIsDemo} onChange={(e) => setDocIsDemo(e.target.checked)} className="accent-forest" /> Demo doc
              </label>
              <Button type="button" size="sm" variant="secondary" disabled={busy || !docFile} onClick={uploadDoc}>
                <Upload className="h-3.5 w-3.5" /> Upload Document (PDF/JPG/PNG)
              </Button>
            </div>
          )}
        </div>
      )}
    </Card>
  );
};
