import React, { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { ArrowLeft, ShieldAlert } from 'lucide-react';
import { useApp } from '../contexts/AppContext';
import { BrandLogo, Button, Card } from '../components/UI';
import { apiFetch } from '../services/api';

const loginSchema = z.object({
  identifier: z.string().min(4, 'Enter phone number or email'),
  password: z.string().min(4, 'Enter password'),
});

const registerSchema = z.object({
  full_name: z.string().min(2, 'Enter full name'),
  phone: z.string().min(8, 'Enter valid phone number'),
  email: z.string().email('Enter valid email').optional().or(z.literal('')),
  password: z.string().min(6, 'Minimum 6 characters'),
  role: z.enum(['farmer', 'buyer', 'fpo_coordinator']),
  preferred_language: z.enum(['te', 'en']),
  village: z.string().min(2, 'Enter village or city'),
  district: z.string().min(2, 'Enter district'),
  business_name: z.string().optional(),
  fpo_name: z.string().optional(),
  coordinator_id: z.string().optional(),
  preferred_crop: z.string().optional(),
  preferred_crop_subtype: z.string().optional(),
  preferred_varieties_text: z.string().optional(),
  required_quantity: z.string().optional(),
  required_quantity_unit: z.enum(['kg', 'quintal', 'tonne']).optional(),
  max_price_per_kg: z.string().optional(),
  procurement_area: z.string().optional(),
  consent_granted: z.literal(true, { errorMap: () => ({ message: 'Consent is required to continue' }) }),
});

function roleHome(role: string) {
  if (role === 'admin') return '/admin';
  if (role === 'buyer') return '/buyer';
  if (role === 'fpo_coordinator') return '/coordinator';
  return '/farmer';
}

export const LoginPage: React.FC = () => {
  const { login, register: registerUser, pushToast } = useApp();
  const navigate = useNavigate();
  const [err, setErr] = useState('');
  const [fpoList, setFpoList] = useState<Array<{ id: string; fpo_name: string; district: string }>>([]);
  const [fpoMode, setFpoMode] = useState<'login' | 'register'>('login');
  const [fpoErr, setFpoErr] = useState('');
  const [fpoBusy, setFpoBusy] = useState(false);
  const [selectedFpoId, setSelectedFpoId] = useState('');
  const [fpoLoginForm, setFpoLoginForm] = useState({ identifier: '', password: '' });
  const [fpoRegForm, setFpoRegForm] = useState({
    full_name: '',
    phone: '',
    village: '',
    district: 'Guntur',
    password: '',
    preferred_language: 'te',
  });

  useEffect(() => {
    apiFetch<Array<{ id: string; fpo_name: string; district: string }>>('/api/fpo-coordinators/public')
      .then((rows) => {
        setFpoList(rows);
        if (rows.length > 0) setSelectedFpoId((cur) => cur || rows[0].id);
      })
      .catch(() => {});
  }, []);

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<z.infer<typeof loginSchema>>({ resolver: zodResolver(loginSchema) });

  const onSubmit = async (vals: z.infer<typeof loginSchema>) => {
    setErr('');
    try {
      const user = await login(vals.identifier, vals.password);
      pushToast(`Signed in as ${user.full_name}`, 'success');
      navigate(roleHome(user.role));
    } catch (e: any) {
      setErr(e.message || 'Sign in failed');
    }
  };

  const handleFpoFarmerLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setFpoErr('');
    setFpoBusy(true);
    try {
      const user = await login(fpoLoginForm.identifier, fpoLoginForm.password);
      const chosen = fpoList.find((f) => f.id === selectedFpoId);
      pushToast(
        chosen ? `Signed in as ${user.full_name} (Under ${chosen.fpo_name})` : `Signed in as ${user.full_name}`,
        'success'
      );
      navigate(roleHome(user.role));
    } catch (ex: any) {
      setFpoErr(ex.message || 'Sign in failed');
    } finally {
      setFpoBusy(false);
    }
  };

  const handleFpoFarmerRegister = async (e: React.FormEvent) => {
    e.preventDefault();
    setFpoErr('');
    if (!selectedFpoId) {
      setFpoErr('Please select an FPO coordinator first.');
      return;
    }
    setFpoBusy(true);
    try {
      const user = await registerUser({
        full_name: fpoRegForm.full_name.trim(),
        phone: fpoRegForm.phone.trim(),
        village: fpoRegForm.village.trim(),
        district: fpoRegForm.district.trim(),
        password: fpoRegForm.password,
        preferred_language: fpoRegForm.preferred_language,
        role: 'farmer',
        coordinator_id: selectedFpoId,
        consent_granted: true,
      });
      const chosen = fpoList.find((f) => f.id === selectedFpoId);
      pushToast(`Farmer registered under ${chosen?.fpo_name || 'FPO'}!`, 'success');
      navigate(roleHome(user.role));
    } catch (ex: any) {
      setFpoErr(ex.message || 'Registration failed');
    } finally {
      setFpoBusy(false);
    }
  };

  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-canvas p-4 py-10 dark:bg-[#0e1714]">
      <div className="mb-6 flex w-full max-w-4xl items-center justify-between">
        <Link to="/"><BrandLogo /></Link>
        <Link to="/" className="inline-flex items-center gap-1 text-xs font-semibold text-forest hover:underline">
          <ArrowLeft className="h-3.5 w-3.5" /> Back Home
        </Link>
      </div>

      <div className="grid w-full max-w-4xl gap-5 md:grid-cols-2">
        {/* Original Normal Login Card (kept completely unchanged) */}
        <Card className="w-full p-6">
          <h1 className="text-2xl font-extrabold text-charcoal dark:text-white">Sign in to RythuBid AI</h1>
          <p className="mt-1 text-sm text-slate-500">Access your Farmer, Buyer, Coordinator, or Admin workspace.</p>

          {err && (
            <div className="mt-4 flex items-center gap-2 rounded-xl border border-red-200 bg-red-50 p-3 text-xs font-semibold text-red-700">
              <ShieldAlert className="h-4 w-4 shrink-0" /> {err}
            </div>
          )}

          <form onSubmit={handleSubmit(onSubmit)} className="mt-5 space-y-4">
            <div>
              <label className="mb-1 block text-xs font-bold uppercase text-slate-600 dark:text-slate-300">Phone or Email</label>
              <input {...register('identifier')} placeholder="farmer@rythusaarathi.demo or phone" className="w-full rounded-xl border border-sage-light px-3.5 py-2.5 text-sm dark:border-emerald-800 dark:bg-[#0e1714]" />
              {errors.identifier && <p className="mt-1 text-xs text-red-600">{errors.identifier.message}</p>}
            </div>
            <div>
              <label className="mb-1 block text-xs font-bold uppercase text-slate-600 dark:text-slate-300">Password</label>
              <input type="password" {...register('password')} placeholder="••••••••" className="w-full rounded-xl border border-sage-light px-3.5 py-2.5 text-sm dark:border-emerald-800 dark:bg-[#0e1714]" />
              {errors.password && <p className="mt-1 text-xs text-red-600">{errors.password.message}</p>}
            </div>
            <Button type="submit" className="w-full" disabled={isSubmitting}>
              {isSubmitting ? 'Signing in...' : 'Sign In'}
            </Button>
          </form>

          <div className="mt-6 rounded-xl border border-emerald-200 bg-emerald-50/70 p-3.5 text-xs text-emerald-950 dark:border-emerald-900 dark:bg-emerald-950/30 dark:text-emerald-200">
            <p className="font-bold">Real Registered Accounts Only</p>
            <p className="mt-1 text-[11px] text-emerald-900/90 dark:text-emerald-300">
              Dummy/sample demo accounts are disabled so matching works strictly between real registered Farmers and Buyers. Sign in with your phone/email or{' '}
              <Link to="/register" className="font-bold underline">register a new account</Link>.
            </p>
          </div>

          <p className="mt-5 text-center text-xs text-slate-600 dark:text-slate-400">
            New to RythuBid AI?{' '}
            <Link to="/register" className="font-bold text-forest hover:underline">Create an account</Link>
          </p>
        </Card>

        {/* New Side-by-Side Card: Farmer Under FPO */}
        <Card className="w-full border-emerald-200 p-6 dark:border-emerald-800">
          <div className="flex items-start justify-between gap-2">
            <div>
              <span className="inline-block rounded-full bg-forest/10 px-2.5 py-0.5 text-[10px] font-bold uppercase tracking-wide text-forest dark:bg-emerald-950 dark:text-emerald-300">
                Farmer Portal
              </span>
              <h2 className="mt-1.5 text-2xl font-extrabold text-charcoal dark:text-white">Under FPO</h2>
              <p className="mt-1 text-sm text-slate-500">Sign in or register as a farmer linked to an FPO coordinator.</p>
            </div>
          </div>

          {/* Toggle between Sign In & Register Under FPO */}
          <div className="mt-4 grid grid-cols-2 rounded-xl border border-sage-light bg-canvas p-1 text-xs font-bold dark:border-emerald-800 dark:bg-[#0e1714]">
            <button
              type="button"
              onClick={() => { setFpoMode('login'); setFpoErr(''); }}
              className={`rounded-lg py-1.5 transition ${fpoMode === 'login' ? 'bg-forest text-white shadow-sm' : 'text-slate-600 dark:text-slate-300'}`}
            >
              Sign In
            </button>
            <button
              type="button"
              onClick={() => { setFpoMode('register'); setFpoErr(''); }}
              className={`rounded-lg py-1.5 transition ${fpoMode === 'register' ? 'bg-forest text-white shadow-sm' : 'text-slate-600 dark:text-slate-300'}`}
            >
              Register Under FPO
            </button>
          </div>

          {fpoErr && (
            <div className="mt-3 flex items-center gap-2 rounded-xl border border-red-200 bg-red-50 p-2.5 text-xs font-semibold text-red-700">
              <ShieldAlert className="h-4 w-4 shrink-0" /> {fpoErr}
            </div>
          )}

          {/* FPO Selector */}
          <div className="mt-4">
            <label className="mb-1 block text-xs font-bold uppercase text-slate-600 dark:text-slate-300">
              Select FPO / Coordinator
            </label>
            {fpoList.length === 0 ? (
              <p className="rounded-xl border border-amber-200 bg-amber-50 p-2.5 text-xs text-amber-900">
                No FPO coordinators registered yet. Register one under{' '}
                <Link to="/register" className="font-bold underline">Create Account → FPO</Link>.
              </p>
            ) : (
              <select
                value={selectedFpoId}
                onChange={(e) => setSelectedFpoId(e.target.value)}
                className="w-full rounded-xl border border-sage-light bg-white px-3.5 py-2.5 text-sm font-semibold dark:border-emerald-800 dark:bg-[#0e1714]"
              >
                {fpoList.map((f) => (
                  <option key={f.id} value={f.id}>
                    {f.fpo_name} — {f.district}
                  </option>
                ))}
              </select>
            )}
          </div>

          {fpoMode === 'login' ? (
            <form onSubmit={handleFpoFarmerLogin} className="mt-4 space-y-3.5">
              <div>
                <label className="mb-1 block text-xs font-bold uppercase text-slate-600 dark:text-slate-300">Farmer Phone or Email</label>
                <input
                  required
                  value={fpoLoginForm.identifier}
                  onChange={(e) => setFpoLoginForm({ ...fpoLoginForm, identifier: e.target.value })}
                  placeholder="Enter registered phone or email"
                  className="w-full rounded-xl border border-sage-light px-3.5 py-2.5 text-sm dark:border-emerald-800 dark:bg-[#0e1714]"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-bold uppercase text-slate-600 dark:text-slate-300">Password</label>
                <input
                  required
                  type="password"
                  value={fpoLoginForm.password}
                  onChange={(e) => setFpoLoginForm({ ...fpoLoginForm, password: e.target.value })}
                  placeholder="••••••••"
                  className="w-full rounded-xl border border-sage-light px-3.5 py-2.5 text-sm dark:border-emerald-800 dark:bg-[#0e1714]"
                />
              </div>
              <Button type="submit" className="w-full" disabled={fpoBusy || fpoList.length === 0}>
                {fpoBusy ? 'Signing in...' : 'Sign In Under FPO'}
              </Button>
            </form>
          ) : (
            <form onSubmit={handleFpoFarmerRegister} className="mt-4 space-y-3">
              <div className="grid grid-cols-2 gap-2.5">
                <input
                  required
                  placeholder="Full Name"
                  value={fpoRegForm.full_name}
                  onChange={(e) => setFpoRegForm({ ...fpoRegForm, full_name: e.target.value })}
                  className="w-full rounded-xl border border-sage-light px-3 py-2 text-sm dark:border-emerald-800 dark:bg-[#0e1714]"
                />
                <input
                  required
                  placeholder="Phone Number"
                  value={fpoRegForm.phone}
                  onChange={(e) => setFpoRegForm({ ...fpoRegForm, phone: e.target.value })}
                  className="w-full rounded-xl border border-sage-light px-3 py-2 text-sm dark:border-emerald-800 dark:bg-[#0e1714]"
                />
                <input
                  required
                  placeholder="Village"
                  value={fpoRegForm.village}
                  onChange={(e) => setFpoRegForm({ ...fpoRegForm, village: e.target.value })}
                  className="w-full rounded-xl border border-sage-light px-3 py-2 text-sm dark:border-emerald-800 dark:bg-[#0e1714]"
                />
                <input
                  required
                  placeholder="District"
                  value={fpoRegForm.district}
                  onChange={(e) => setFpoRegForm({ ...fpoRegForm, district: e.target.value })}
                  className="w-full rounded-xl border border-sage-light px-3 py-2 text-sm dark:border-emerald-800 dark:bg-[#0e1714]"
                />
              </div>
              <input
                required
                minLength={6}
                type="password"
                placeholder="Create Password (min 6 chars)"
                value={fpoRegForm.password}
                onChange={(e) => setFpoRegForm({ ...fpoRegForm, password: e.target.value })}
                className="w-full rounded-xl border border-sage-light px-3 py-2 text-sm dark:border-emerald-800 dark:bg-[#0e1714]"
              />
              <Button type="submit" className="w-full" disabled={fpoBusy || fpoList.length === 0}>
                {fpoBusy ? 'Registering...' : 'Register Farmer Under Selected FPO'}
              </Button>
            </form>
          )}
        </Card>
      </div>
    </div>
  );
};

export const RegisterPage: React.FC = () => {
  const { register: registerUser, pushToast } = useApp();
  const navigate = useNavigate();
  const [err, setErr] = useState('');
  const [fpoList, setFpoList] = useState<Array<{ id: string; fpo_name: string; district: string }>>([]);
  useEffect(() => {
    apiFetch<Array<{ id: string; fpo_name: string; district: string }>>('/api/fpo-coordinators/public')
      .then(setFpoList)
      .catch(() => {});
  }, []);
  const {
    register,
    handleSubmit,
    watch,
    formState: { errors, isSubmitting },
  } = useForm<z.infer<typeof registerSchema>>({
    resolver: zodResolver(registerSchema),
    defaultValues: {
      role: 'farmer',
      preferred_language: 'te',
      district: 'Guntur',
      required_quantity_unit: 'kg',
      preferred_crop_subtype: 'any',
      consent_granted: true,
    },
  });
  const role = watch('role');

  const onSubmit = async (vals: z.infer<typeof registerSchema>) => {
    setErr('');
    try {
      const payload: Record<string, any> = {
        full_name: vals.full_name,
        phone: vals.phone,
        email: vals.email || null,
        password: vals.password,
        role: vals.role,
        preferred_language: vals.preferred_language,
        village: vals.village,
        district: vals.district,
        business_name: vals.business_name,
        fpo_name: vals.fpo_name,
        coordinator_id: vals.role === 'farmer' && vals.coordinator_id ? vals.coordinator_id : null,
        consent_granted: vals.consent_granted,
      };
      if (vals.role === 'buyer' && vals.preferred_crop?.trim()) {
        payload.preferred_crop = vals.preferred_crop.trim();
        payload.preferred_crop_subtype = vals.preferred_crop_subtype || 'any';
        payload.preferred_varieties = (vals.preferred_varieties_text || '')
          .split(',')
          .map((s) => s.trim())
          .filter(Boolean);
        if (vals.required_quantity && Number(vals.required_quantity) > 0) {
          payload.required_quantity = Number(vals.required_quantity);
          payload.required_quantity_unit = vals.required_quantity_unit || 'kg';
        }
        if (vals.max_price_per_kg && Number(vals.max_price_per_kg) > 0) {
          payload.max_price_per_kg = Number(vals.max_price_per_kg);
        }
        payload.procurement_area = vals.procurement_area || vals.district;
      }
      const user = await registerUser(payload);
      pushToast('Account created successfully!', 'success');
      navigate(roleHome(user.role));
    } catch (e: any) {
      setErr(e.message || 'Registration failed');
    }
  };

  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-canvas p-4 py-10 dark:bg-[#0e1714]">
      <div className="mb-6 flex w-full max-w-lg items-center justify-between">
        <Link to="/"><BrandLogo /></Link>
        <Link to="/login" className="text-xs font-semibold text-forest hover:underline">Already have an account?</Link>
      </div>
      <Card className="w-full max-w-lg p-6">
        <h1 className="text-2xl font-extrabold text-charcoal dark:text-white">Create RythuBid AI Account</h1>
        <p className="mt-1 text-sm text-slate-500">Join as a farmer, buyer, or FPO coordinator.</p>
        {err && <div className="mt-4 rounded-xl border border-red-200 bg-red-50 p-3 text-xs font-semibold text-red-700">{err}</div>}
        <form onSubmit={handleSubmit(onSubmit)} className="mt-5 grid gap-3 sm:grid-cols-2">
          <div className="sm:col-span-2">
            <label className="mb-1 block text-xs font-bold uppercase text-slate-600">Role</label>
            <select {...register('role')} className="w-full rounded-xl border border-sage-light px-3.5 py-2.5 text-sm dark:border-emerald-800 dark:bg-[#0e1714]">
              <option value="farmer">Farmer (రైతు)</option>
              <option value="buyer">Buyer / Trader / Processor</option>
              <option value="fpo_coordinator">FPO / Field Coordinator</option>
            </select>
          </div>
          <div>
            <label className="mb-1 block text-xs font-bold uppercase text-slate-600">Full Name</label>
            <input {...register('full_name')} className="w-full rounded-xl border border-sage-light px-3 py-2 text-sm dark:border-emerald-800 dark:bg-[#0e1714]" />
            {errors.full_name && <p className="text-xs text-red-600">{errors.full_name.message}</p>}
          </div>
          <div>
            <label className="mb-1 block text-xs font-bold uppercase text-slate-600">Phone Number</label>
            <input {...register('phone')} className="w-full rounded-xl border border-sage-light px-3 py-2 text-sm dark:border-emerald-800 dark:bg-[#0e1714]" />
            {errors.phone && <p className="text-xs text-red-600">{errors.phone.message}</p>}
          </div>
          <div>
            <label className="mb-1 block text-xs font-bold uppercase text-slate-600">Email (optional)</label>
            <input {...register('email')} className="w-full rounded-xl border border-sage-light px-3 py-2 text-sm dark:border-emerald-800 dark:bg-[#0e1714]" />
            {errors.email && <p className="text-xs text-red-600">{errors.email.message}</p>}
          </div>
          <div>
            <label className="mb-1 block text-xs font-bold uppercase text-slate-600">Language</label>
            <select {...register('preferred_language')} className="w-full rounded-xl border border-sage-light px-3 py-2 text-sm dark:border-emerald-800 dark:bg-[#0e1714]">
              <option value="te">తెలుగు (Telugu)</option>
              <option value="en">English</option>
            </select>
          </div>
          <div>
            <label className="mb-1 block text-xs font-bold uppercase text-slate-600">Village / City</label>
            <input {...register('village')} className="w-full rounded-xl border border-sage-light px-3 py-2 text-sm dark:border-emerald-800 dark:bg-[#0e1714]" />
            {errors.village && <p className="text-xs text-red-600">{errors.village.message}</p>}
          </div>
          <div>
            <label className="mb-1 block text-xs font-bold uppercase text-slate-600">District</label>
            <input {...register('district')} className="w-full rounded-xl border border-sage-light px-3 py-2 text-sm dark:border-emerald-800 dark:bg-[#0e1714]" />
            {errors.district && <p className="text-xs text-red-600">{errors.district.message}</p>}
          </div>
          {role === 'farmer' && fpoList.length > 0 && (
            <div className="sm:col-span-2">
              <label className="mb-1 block text-xs font-bold uppercase text-slate-600">
                Link to FPO / Field Coordinator (Optional)
              </label>
              <select {...register('coordinator_id')} className="w-full rounded-xl border border-sage-light px-3 py-2 text-sm dark:border-emerald-800 dark:bg-[#0e1714]">
                <option value="">Independent Farmer (No FPO)</option>
                {fpoList.map((f) => (
                  <option key={f.id} value={f.id}>
                    {f.fpo_name} — {f.district}
                  </option>
                ))}
              </select>
            </div>
          )}
          {role === 'buyer' && (
            <>
              <div className="sm:col-span-2">
                <label className="mb-1 block text-xs font-bold uppercase text-slate-600">Business Name</label>
                <input {...register('business_name')} placeholder="e.g., Guntur Spice Traders" className="w-full rounded-xl border border-sage-light px-3 py-2 text-sm dark:border-emerald-800 dark:bg-[#0e1714]" />
              </div>
              <div className="rounded-xl border border-emerald-200 bg-emerald-50/50 p-3 sm:col-span-2 dark:border-emerald-900 dark:bg-emerald-950/20">
                <p className="mb-2 text-[11px] font-bold uppercase text-forest dark:text-emerald-300">
                  Purchasing Requirements (Makes You Discoverable to Farmers Immediately)
                </p>
                <div className="grid gap-2.5 sm:grid-cols-2">
                  <div>
                    <label className="mb-0.5 block text-[11px] font-semibold">Preferred Crop</label>
                    <input {...register('preferred_crop')} placeholder="e.g., Red Chilli, Paddy, Cotton" className="w-full rounded-lg border border-sage-light bg-white px-2.5 py-1.5 text-xs dark:border-emerald-800 dark:bg-[#0e1714]" />
                  </div>
                  <div>
                    <label className="mb-0.5 block text-[11px] font-semibold">Subtype</label>
                    <select {...register('preferred_crop_subtype')} className="w-full rounded-lg border border-sage-light bg-white px-2.5 py-1.5 text-xs dark:border-emerald-800 dark:bg-[#0e1714]">
                      <option value="any">Any / All</option>
                      <option value="dried_red">Dried Red Chilli (ఎండు మిర్చి)</option>
                      <option value="fresh_green">Fresh Green Chilli (పచ్చి మిర్చి)</option>
                    </select>
                  </div>
                  <div>
                    <label className="mb-0.5 block text-[11px] font-semibold">Accepted Varieties</label>
                    <input {...register('preferred_varieties_text')} placeholder="e.g., Teja (S17), All" className="w-full rounded-lg border border-sage-light bg-white px-2.5 py-1.5 text-xs dark:border-emerald-800 dark:bg-[#0e1714]" />
                  </div>
                  <div>
                    <label className="mb-0.5 block text-[11px] font-semibold">Required Qty &amp; Unit</label>
                    <div className="flex gap-1">
                      <input type="number" {...register('required_quantity')} placeholder="5000" className="w-full rounded-lg border border-sage-light bg-white px-2.5 py-1.5 text-xs dark:border-emerald-800 dark:bg-[#0e1714]" />
                      <select {...register('required_quantity_unit')} className="rounded-lg border border-sage-light bg-white px-1.5 py-1.5 text-xs dark:border-emerald-800 dark:bg-[#0e1714]">
                        <option value="kg">kg</option>
                        <option value="quintal">qtl</option>
                        <option value="tonne">ton</option>
                      </select>
                    </div>
                  </div>
                  <div>
                    <label className="mb-0.5 block text-[11px] font-semibold">Max Price ₹/kg (optional)</label>
                    <input type="number" step="0.5" {...register('max_price_per_kg')} placeholder="175" className="w-full rounded-lg border border-sage-light bg-white px-2.5 py-1.5 text-xs dark:border-emerald-800 dark:bg-[#0e1714]" />
                  </div>
                  <div>
                    <label className="mb-0.5 block text-[11px] font-semibold">Procurement Area</label>
                    <input {...register('procurement_area')} placeholder="Guntur, Tenali" className="w-full rounded-lg border border-sage-light bg-white px-2.5 py-1.5 text-xs dark:border-emerald-800 dark:bg-[#0e1714]" />
                  </div>
                </div>
              </div>
            </>
          )}
          {role === 'fpo_coordinator' && (
            <div className="sm:col-span-2">
              <label className="mb-1 block text-xs font-bold uppercase text-slate-600">FPO Name</label>
              <input {...register('fpo_name')} className="w-full rounded-xl border border-sage-light px-3 py-2 text-sm dark:border-emerald-800 dark:bg-[#0e1714]" />
            </div>
          )}
          <div className="sm:col-span-2">
            <label className="mb-1 block text-xs font-bold uppercase text-slate-600">Password</label>
            <input type="password" {...register('password')} className="w-full rounded-xl border border-sage-light px-3 py-2 text-sm dark:border-emerald-800 dark:bg-[#0e1714]" />
            {errors.password && <p className="text-xs text-red-600">{errors.password.message}</p>}
          </div>
          <label className="flex items-start gap-2 text-xs text-slate-600 sm:col-span-2 dark:text-slate-300">
            <input type="checkbox" {...register('consent_granted')} className="mt-0.5 accent-forest" />
            <span>I consent to RythuBid AI storing my profile and contacting me regarding auctions I participate in (no unsolicited calls).</span>
          </label>
          {errors.consent_granted && <p className="text-xs text-red-600 sm:col-span-2">{errors.consent_granted.message}</p>}
          <div className="sm:col-span-2">
            <Button type="submit" className="w-full" disabled={isSubmitting}>
              {isSubmitting ? 'Creating account...' : 'Create Account'}
            </Button>
          </div>
        </form>
      </Card>
    </div>
  );
};
