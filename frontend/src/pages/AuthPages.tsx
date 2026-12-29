import React, { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { ArrowLeft, Check, Eye, EyeOff, Globe, ShieldAlert } from 'lucide-react';
import { RythuBotCharacter } from '../components/RythuBot';
import { AgriculturalIllustration } from '../components/AgriculturalIllustration';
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
  legal_business_name: z.string().optional(),
  business_address: z.string().optional(),
  gst_number: z.string().optional(),
  fpo_name: z.string().optional(),
  coordinator_id: z.string().optional(),
  mandal: z.string().optional(),
  farmer_category: z.enum(['owner_cultivator', 'tenant_farmer', 'sharecropper', 'other']).optional(),
  crops_cultivated_text: z.string().optional(),
  land_area_acres: z.string().optional(),
  is_demo_application: z.boolean().optional(),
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
  const { login, pushToast, lang, setLang } = useApp();
  const navigate = useNavigate();
  const [err, setErr] = useState('');
  const [showPw, setShowPw] = useState(false);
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

  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-[#FFF9EC] px-4 py-8">
      <div className="mb-6 flex w-full max-w-md items-center justify-between">
        <Link to="/"><BrandLogo /></Link>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setLang(lang === 'en' ? 'te' : 'en')}
            className="inline-flex items-center gap-1 rounded-xl border-2 border-[#D4E3C3] bg-white px-2.5 py-1 text-xs font-extrabold text-[#283B2A]"
          >
            <Globe className="h-3.5 w-3.5 text-[#367C39]" />
            {lang === 'en' ? 'తెలుగు' : 'EN'}
          </button>
          <Link to="/" className="inline-flex items-center gap-1 text-xs font-extrabold text-[#5F705D] hover:text-[#283B2A]">
            <ArrowLeft className="h-3.5 w-3.5" /> {lang === 'te' ? 'హోమ్' : 'Home'}
          </Link>
        </div>
      </div>

      <Card className={`w-full max-w-md p-6 sm:p-8 ${lang === 'te' ? 'telugu-text' : ''}`}>
        <div className="mb-3 flex flex-col items-center text-center">
          <RythuBotCharacter state={err ? 'error' : 'greeting'} size="sm" />
          <h1 className="mt-2 font-display text-2xl font-bold text-[#283B2A]">
            {lang === 'te' ? 'తిరిగి స్వాగతం!' : 'Welcome back!'}
          </h1>
          <p className="mt-1 text-sm font-semibold text-[#5F705D]">
            {lang === 'te' ? 'రైతుసారథి AI లోకి సైన్ ఇన్ చేయండి.' : 'Sign in to continue to RythuSaarathi AI.'}
          </p>
        </div>

        {err && (
          <div className="mt-4 flex items-center gap-2 rounded-2xl border-2 border-[#D9534F] bg-[#FDECEC] p-3 text-xs font-bold text-[#8C2623]">
            <ShieldAlert className="h-4 w-4 shrink-0" /> {err}
          </div>
        )}

        <form onSubmit={handleSubmit(onSubmit)} className="mt-5 space-y-4">
          <div>
            <label className="mb-1 block text-xs font-extrabold text-[#283B2A]">
              {lang === 'te' ? 'ఫోన్ నంబర్ లేదా ఈమెయిల్' : 'Phone or Email'}
            </label>
            <input {...register('identifier')} placeholder={lang === 'te' ? 'నమోదు చేసిన ఫోన్ లేదా ఈమెయిల్' : 'Enter registered phone or email'} className="w-full rounded-2xl border-2 border-[#D4E3C3] bg-[#FFF9EC] px-4 py-3 text-sm font-semibold transition focus:border-[#76B947] focus:bg-white" />
            {errors.identifier && <p className="mt-1 text-xs font-bold text-[#D9534F]">{errors.identifier.message}</p>}
          </div>
          <div>
            <label className="mb-1 block text-xs font-extrabold text-[#283B2A]">
              {lang === 'te' ? 'పాస్‌వర్డ్' : 'Password'}
            </label>
            <div className="relative">
              <input type={showPw ? 'text' : 'password'} {...register('password')} placeholder="••••••••" className="w-full rounded-2xl border-2 border-[#D4E3C3] bg-[#FFF9EC] px-4 py-3 pr-11 text-sm font-semibold transition focus:border-[#76B947] focus:bg-white" />
              <button
                type="button"
                onClick={() => setShowPw((v) => !v)}
                aria-label={showPw ? 'Hide password' : 'Show password'}
                className="absolute right-3 top-1/2 -translate-y-1/2 p-1 text-[#5F705D] hover:text-[#283B2A]"
              >
                {showPw ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
              </button>
            </div>
            {errors.password && <p className="mt-1 text-xs font-bold text-[#D9534F]">{errors.password.message}</p>}
          </div>
          <Button type="submit" size="lg" variant="primary" className="w-full uppercase tracking-wider" disabled={isSubmitting}>
            {isSubmitting ? (lang === 'te' ? 'సైన్ ఇన్ అవుతోంది...' : 'Signing in...') : (lang === 'te' ? 'సైన్ ఇన్' : 'Sign In')}
          </Button>
        </form>

        <div className="mt-5 rounded-2xl border-2 border-[#76B947]/40 bg-[#E8F2DC]/70 p-3 text-center text-xs text-[#367C39]">
          <p className="font-extrabold">{lang === 'te' ? 'నిజమైన నమోదిత ఖాతాలు మాత్రమే' : 'Real Registered Accounts Only'}</p>
          <p className="mt-0.5 font-semibold opacity-90">
            {lang === 'te' ? 'ధృవీకరించబడిన రైతులు, FPOలు మరియు కొనుగోలుదారులు నేరుగా కలుస్తారు.' : 'Verified Farmers, FPOs and Buyers connect directly.'}
          </p>
        </div>

        <p className="mt-4 text-center text-sm font-bold text-[#5F705D]">
          {lang === 'te' ? 'కొత్తవారా?' : 'New here?'}{' '}
          <Link to="/register" className="text-[#367C39] hover:underline">
            {lang === 'te' ? 'ఖాతా తెరవండి' : 'Create an account'}
          </Link>
        </p>
        <p className="mt-1 text-center text-[11px] font-semibold text-[#5F705D]">
          {lang === 'te' ? (
            <>FPO కింద చేరాలనుకుంటున్నారా? <strong>ఖాతా తెరవండి → రైతు → Under FPO</strong> ఎంచుకోండి.</>
          ) : (
            <>Joining under an FPO? Open <strong>Create an account → Farmer → Under FPO</strong>.</>
          )}
        </p>
      </Card>
    </div>
  );
};

export const RegisterPage: React.FC = () => {
  const { register: registerUser, pushToast, lang, setLang } = useApp();
  const navigate = useNavigate();
  const [err, setErr] = useState('');
  const [farmerType, setFarmerType] = useState<'individual' | 'fpo'>('individual');
  const [fpoList, setFpoList] = useState<Array<{ id: string; fpo_name: string; coordinator_name?: string; district: string }>>([]);
  const [fpoLoading, setFpoLoading] = useState(false);
  const [fpoError, setFpoError] = useState('');
  const [gstCheck, setGstCheck] = useState<any>(null);
  const {
    register,
    handleSubmit,
    watch,
    setValue,
    formState: { errors, isSubmitting },
  } = useForm<z.infer<typeof registerSchema>>({
    resolver: zodResolver(registerSchema),
    defaultValues: {
      role: 'farmer',
      preferred_language: 'te',
      district: 'Guntur',
      coordinator_id: '',
      farmer_category: 'owner_cultivator',
      is_demo_application: false,
      required_quantity_unit: 'kg',
      preferred_crop_subtype: 'any',
      consent_granted: true,
    },
  });
  const role = watch('role');
  const selectedCoordinatorId = watch('coordinator_id') || '';

  const fetchRealFpos = async (autoSelectFirst = false) => {
    setFpoLoading(true);
    setFpoError('');
    try {
      const list = await apiFetch<Array<{ id: string; fpo_name: string; coordinator_name?: string; district: string }>>(
        `/api/fpo-coordinators/public?_t=${Date.now()}`,
        { cache: 'no-store' }
      );
      setFpoList(list);
      if (autoSelectFirst && list.length > 0) {
        const cur = watch('coordinator_id');
        if (!cur || !list.some((f) => f.id === cur)) {
          setValue('coordinator_id', list[0].id, { shouldValidate: true });
        }
      }
    } catch (e: any) {
      setFpoList([]);
      setFpoError(e?.message || 'Could not load registered FPO list from server.');
    } finally {
      setFpoLoading(false);
    }
  };

  useEffect(() => {
    fetchRealFpos(false);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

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
        legal_business_name: vals.legal_business_name || vals.business_name,
        business_address: vals.business_address || `${vals.village}, ${vals.district}`,
        gst_number: vals.role === 'buyer' ? (vals.gst_number || '').trim().toUpperCase() || null : null,
        fpo_name: vals.fpo_name,
        coordinator_id: vals.role === 'farmer' && farmerType === 'fpo' && vals.coordinator_id ? vals.coordinator_id : null,
        verification_fpo_id: vals.role === 'farmer' && vals.coordinator_id ? vals.coordinator_id : null,
        mandal: vals.mandal || '',
        farmer_category: vals.farmer_category || 'owner_cultivator',
        crops_cultivated: (vals.crops_cultivated_text || '').split(',').map((s) => s.trim()).filter(Boolean),
        land_area_acres: vals.land_area_acres && Number(vals.land_area_acres) > 0 ? Number(vals.land_area_acres) : null,
        is_demo_application: Boolean(vals.is_demo_application),
        consent_granted: vals.consent_granted,
      };
      if (vals.role === 'farmer' && farmerType === 'fpo' && !payload.coordinator_id) {
        setErr('Please select an FPO coordinator to register under FPO.');
        return;
      }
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
        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={() => setLang(lang === 'en' ? 'te' : 'en')}
            aria-label="Toggle language"
            className="inline-flex items-center gap-1 rounded-xl border-2 border-[#D4E3C3] bg-white px-2.5 py-1 text-xs font-extrabold text-[#283B2A]"
          >
            <Globe className="h-3.5 w-3.5 text-[#367C39]" />
            {lang === 'en' ? 'తెలుగు' : 'EN'}
          </button>
          <Link to="/login" className="text-xs font-semibold text-forest hover:underline">
            {lang === 'te' ? 'ఇప్పటికే ఖాతా ఉందా?' : 'Already have an account?'}
          </Link>
        </div>
      </div>
      <Card className={`w-full max-w-lg p-6 ${lang === 'te' ? 'telugu-text' : ''}`}>
        <div className="flex items-center gap-3">
          <RythuBotCharacter
            state={err ? 'error' : 'greeting'}
            variant={role === 'buyer' ? 'buyer' : role === 'fpo_coordinator' ? 'fpo' : 'farmer'}
            size="xs"
            className="shrink-0"
          />
          <div>
            <h1 className="font-display text-2xl font-bold text-[#283B2A] dark:text-white">
              {lang === 'te' ? 'రైతుసారథి AI ఖాతా తెరవండి' : 'Create RythuSaarathi AI Account'}
            </h1>
            <p className="text-sm font-semibold text-[#5F705D]">
              {lang === 'te' ? 'రైతు, కొనుగోలుదారు లేదా FPO అధికారిగా చేరండి.' : 'Join as a farmer, buyer, or FPO coordinator.'}
            </p>
          </div>
        </div>
        {err && <div className="mt-4 rounded-xl border-2 border-[#D9534F] bg-[#FDECEC] p-3 text-xs font-bold text-[#8C2623]">{err}</div>}
        <form onSubmit={handleSubmit(onSubmit)} className="mt-5 grid gap-3 sm:grid-cols-2">
          <div className="sm:col-span-2">
            <label className="mb-2 block text-xs font-extrabold text-[#283B2A]">
              {lang === 'te' ? 'మీ పాత్రను ఎంచుకోండి' : 'Choose your role'}
            </label>
            <div className="grid grid-cols-3 gap-2.5">
              {[
                { id: 'farmer', label: lang === 'te' ? 'రైతు' : 'Farmer', sub: lang === 'te' ? 'పంట అమ్మండి' : 'Sell crops', art: 'farmer_field' as const, activeCls: 'border-[#76B947] bg-[#E8F2DC] text-[#367C39]', badgeCls: 'bg-[#76B947]' },
                { id: 'buyer', label: lang === 'te' ? 'కొనుగోలుదారు' : 'Buyer', sub: lang === 'te' ? 'పంట కొనండి' : 'Source produce', art: 'buyer_trader' as const, activeCls: 'border-[#69C9E8] bg-[#E6F6FC] text-[#2881A1]', badgeCls: 'bg-[#3FA3C6]' },
                { id: 'fpo_coordinator', label: 'FPO', sub: lang === 'te' ? 'సమీకరణ & ధృవీకరణ' : 'Pool & verify', art: 'fpo_group' as const, activeCls: 'border-[#E88B59] bg-[#FDEEE5] text-[#C46838]', badgeCls: 'bg-[#E88B59]' },
              ].map(({ id, label, sub, art, activeCls, badgeCls }) => {
                const active = role === id;
                return (
                  <button
                    key={id}
                    type="button"
                    onClick={() => setValue('role', id as any, { shouldValidate: true })}
                    className={`relative flex flex-col items-center rounded-2xl border-2 p-2.5 text-center transition ${
                      active ? `${activeCls} shadow-subtle` : 'border-[#D4E3C3] bg-white text-[#283B2A] hover:bg-[#FFF9EC]'
                    }`}
                  >
                    {active && (
                      <span className={`absolute -right-1.5 -top-1.5 flex h-5 w-5 items-center justify-center rounded-full ${badgeCls} text-white`}>
                        <Check className="h-3 w-3 stroke-[3]" />
                      </span>
                    )}
                    <AgriculturalIllustration name={art} className="h-12 w-14" label={label} />
                    <span className="mt-1 font-display text-sm font-bold">{label}</span>
                    <span className="text-[10px] font-bold opacity-75">{sub}</span>
                  </button>
                );
              })}
            </div>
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
          {role === 'farmer' && (
            <div className="rounded-xl border border-emerald-200 bg-emerald-50/50 p-3 sm:col-span-2 dark:border-emerald-900 dark:bg-emerald-950/20">
              <label className="mb-2 block text-xs font-bold uppercase text-forest dark:text-emerald-300">
                Farmer Registration Type
              </label>
              <div className="grid grid-cols-2 gap-2">
                <button
                  type="button"
                  onClick={() => {
                    setFarmerType('individual');
                    fetchRealFpos(true);
                  }}
                  className={`rounded-xl border px-3 py-2 text-xs font-bold transition ${
                    farmerType === 'individual'
                      ? 'border-forest bg-forest text-white shadow-sm'
                      : 'border-sage-light bg-white text-slate-700 hover:border-forest dark:border-emerald-800 dark:bg-[#0e1714] dark:text-slate-200'
                  }`}
                >
                  Individual Farmer
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setFarmerType('fpo');
                    fetchRealFpos(true);
                  }}
                  className={`rounded-xl border px-3 py-2 text-xs font-bold transition ${
                    farmerType === 'fpo'
                      ? 'border-forest bg-forest text-white shadow-sm'
                      : 'border-sage-light bg-white text-slate-700 hover:border-forest dark:border-emerald-800 dark:bg-[#0e1714] dark:text-slate-200'
                  }`}
                >
                  Under FPO
                </button>
              </div>
              <div className="mt-3">
                <div className="mb-1 flex items-center justify-between">
                  <label className="block text-[11px] font-bold uppercase text-slate-600 dark:text-slate-300">
                    {farmerType === 'fpo'
                      ? `Select FPO / Coordinator (${fpoLoading ? 'loading...' : `${fpoList.length} registered`})`
                      : `Select FPO for Verification (${fpoLoading ? 'loading...' : `${fpoList.length} registered`})`}
                  </label>
                  <button
                    type="button"
                    onClick={() => fetchRealFpos(true)}
                    className="text-[11px] font-bold text-forest hover:underline"
                  >
                    Refresh list
                  </button>
                </div>
                {fpoLoading ? (
                  <p className="rounded-lg border border-sage-light bg-white p-2 text-xs text-slate-500">
                    Loading registered FPOs...
                  </p>
                ) : fpoError ? (
                  <div className="rounded-lg border border-red-200 bg-red-50 p-2 text-xs text-red-700">
                    {fpoError}{' '}
                    <button type="button" onClick={() => fetchRealFpos(true)} className="font-bold underline">
                      Retry
                    </button>
                  </div>
                ) : fpoList.length === 0 ? (
                  <p className="rounded-lg border border-amber-200 bg-amber-50 p-2 text-xs font-semibold text-amber-900">
                    No FPO registered yet.
                  </p>
                ) : (
                  <select
                    value={selectedCoordinatorId}
                    onChange={(e) => setValue('coordinator_id', e.target.value, { shouldValidate: true })}
                    className="w-full rounded-xl border border-sage-light bg-white px-3 py-2 text-sm font-semibold dark:border-emerald-800 dark:bg-[#0e1714]"
                  >
                    <option value="">— Select FPO —</option>
                    {fpoList.map((f) => (
                      <option key={f.id} value={f.id}>
                        {f.fpo_name}{f.coordinator_name ? ` (${f.coordinator_name})` : ''} — {f.district}
                      </option>
                    ))}
                  </select>
                )}
                {farmerType === 'individual' && (
                  <p className="mt-1 text-[10px] font-semibold text-slate-600 dark:text-slate-300">
                    You remain an <strong>Independent Farmer</strong> (not an FPO member). This FPO officer only reviews and verifies your farmer account.
                  </p>
                )}
              </div>
              <div className="mt-3 grid gap-2 sm:grid-cols-2 border-t border-emerald-200/70 pt-3 text-xs">
                <div>
                  <label className="mb-0.5 block text-[11px] font-semibold">Farmer Category</label>
                  <select {...register('farmer_category')} className="w-full rounded-lg border border-sage-light bg-white px-2.5 py-1.5 text-xs dark:border-emerald-800 dark:bg-[#0e1714]">
                    <option value="owner_cultivator">Owner Cultivator</option>
                    <option value="tenant_farmer">Tenant Farmer (No Land Ownership Needed)</option>
                    <option value="sharecropper">Sharecropper</option>
                    <option value="other">Other Cultivator</option>
                  </select>
                </div>
                <div>
                  <label className="mb-0.5 block text-[11px] font-semibold">Mandal</label>
                  <input {...register('mandal')} placeholder="e.g., Tenali" className="w-full rounded-lg border border-sage-light bg-white px-2.5 py-1.5 text-xs dark:border-emerald-800 dark:bg-[#0e1714]" />
                </div>
                <div>
                  <label className="mb-0.5 block text-[11px] font-semibold">Crops Cultivated</label>
                  <input {...register('crops_cultivated_text')} placeholder="e.g., Red Chilli, Paddy" className="w-full rounded-lg border border-sage-light bg-white px-2.5 py-1.5 text-xs dark:border-emerald-800 dark:bg-[#0e1714]" />
                </div>
                <div>
                  <label className="mb-0.5 block text-[11px] font-semibold">Cultivated Area (acres)</label>
                  <input type="number" step="0.1" {...register('land_area_acres')} placeholder="3.5" className="w-full rounded-lg border border-sage-light bg-white px-2.5 py-1.5 text-xs dark:border-emerald-800 dark:bg-[#0e1714]" />
                </div>
                <p className="sm:col-span-2 text-[11px] text-slate-600 dark:text-slate-300">
                  Your selected FPO officer will review your farming details &amp; supporting evidence (Aadhaar is <strong>not</strong> mandatory) before marketplace selling is enabled. You can upload PDF/JPG/PNG evidence right after signup.
                </p>
                <label className="sm:col-span-2 flex items-center gap-2 text-[11px]">
                  <input type="checkbox" {...register('is_demo_application')} className="accent-forest" />
                  <span>Mark as DEMO application (hackathon testing only)</span>
                </label>
              </div>
            </div>
          )}
          {role === 'buyer' && (
            <>
              <div className="sm:col-span-2">
                <label className="mb-1 block text-xs font-bold uppercase text-slate-600">Business Name</label>
                <input {...register('business_name')} placeholder="e.g., Guntur Spice Traders" className="w-full rounded-xl border border-sage-light px-3 py-2 text-sm dark:border-emerald-800 dark:bg-[#0e1714]" />
              </div>
              <div className="rounded-xl border border-amber-200 bg-amber-50/50 p-3 sm:col-span-2 dark:border-amber-900 dark:bg-amber-950/20">
                <p className="mb-2 text-[11px] font-bold uppercase text-amber-900 dark:text-amber-300">
                  GST Business Verification (Marketplace Onboarding Policy)
                </p>
                <div className="grid gap-2 sm:grid-cols-2">
                  <div className="sm:col-span-2">
                    <label className="mb-0.5 block text-[11px] font-semibold">GSTIN (15 characters)</label>
                    <div className="flex gap-1.5">
                      <input {...register('gst_number')} placeholder="37ABCDE1234F1Z5" className="w-full rounded-lg border border-sage-light bg-white px-2.5 py-1.5 font-mono text-xs uppercase dark:border-emerald-800 dark:bg-[#0e1714]" />
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        onClick={async () => {
                          try {
                            const res = await apiFetch('/api/verification/buyer/validate-gstin', {
                              method: 'POST',
                              body: JSON.stringify({ gstin: watch('gst_number') || '' }),
                            });
                            setGstCheck(res);
                          } catch (e: any) {
                            setGstCheck({ errors: [e.message] });
                          }
                        }}
                      >
                        Check
                      </Button>
                    </div>
                  </div>
                  <div>
                    <label className="mb-0.5 block text-[11px] font-semibold">Legal Business Name</label>
                    <input {...register('legal_business_name')} placeholder="As on GST certificate" className="w-full rounded-lg border border-sage-light bg-white px-2.5 py-1.5 text-xs dark:border-emerald-800 dark:bg-[#0e1714]" />
                  </div>
                  <div>
                    <label className="mb-0.5 block text-[11px] font-semibold">Business Address</label>
                    <input {...register('business_address')} placeholder="Street, City, State, PIN" className="w-full rounded-lg border border-sage-light bg-white px-2.5 py-1.5 text-xs dark:border-emerald-800 dark:bg-[#0e1714]" />
                  </div>
                  {gstCheck && (
                    <p className={`sm:col-span-2 text-[11px] font-semibold ${gstCheck.format_valid && gstCheck.checksum_valid && !gstCheck.duplicate_found ? 'text-emerald-800' : 'text-amber-800'}`}>
                      Format: {gstCheck.format_valid ? 'Valid' : 'Invalid'} • Checksum: {gstCheck.checksum_valid ? 'Valid' : 'Invalid'} • Official verification: Pending admin review. {(gstCheck.errors || []).join(' ')}
                    </p>
                  )}
                  <label className="sm:col-span-2 flex items-center gap-2 text-[11px]">
                    <input type="checkbox" {...register('is_demo_application')} className="accent-forest" />
                    <span>Mark as DEMO GST application (synthetic test GSTIN — NOT official verification)</span>
                  </label>
                  <p className="sm:col-span-2 text-[10px] text-slate-600 dark:text-slate-300">
                    Buyer verification is currently optional — registered buyers can immediately receive Farmer/FPO recommendations and submit bids once their purchasing requirements are set.
                  </p>
                </div>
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
            <span>I consent to RythuSaarathi AI storing my profile and contacting me regarding auctions I participate in (no unsolicited calls).</span>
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
