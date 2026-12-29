import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { ArrowLeft, ShieldAlert } from 'lucide-react';
import { useApp } from '../contexts/AppContext';
import { BrandLogo, Button, Card } from '../components/UI';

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
  consent_granted: z.literal(true, { errorMap: () => ({ message: 'Consent is required to continue' }) }),
});

function roleHome(role: string) {
  if (role === 'admin') return '/admin';
  if (role === 'buyer') return '/buyer';
  if (role === 'fpo_coordinator') return '/coordinator';
  return '/farmer';
}

const DEMO_ACCOUNTS = [
  { role: 'Farmer (Tenali Teja Chilli)', id: 'farmer@rythusaarathi.demo' },
  { role: 'Verified Buyer (Guntur)', id: 'buyer@rythusaarathi.demo' },
  { role: 'FPO Coordinator', id: 'fpo@rythusaarathi.demo' },
  { role: 'Admin Console', id: 'admin@rythusaarathi.demo' },
];

export const LoginPage: React.FC = () => {
  const { login, pushToast } = useApp();
  const navigate = useNavigate();
  const [err, setErr] = useState('');
  const {
    register,
    handleSubmit,
    setValue,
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
    <div className="flex min-h-screen flex-col items-center justify-center bg-canvas p-4 dark:bg-[#0e1714]">
      <div className="mb-6 flex w-full max-w-md items-center justify-between">
        <Link to="/"><BrandLogo /></Link>
        <Link to="/" className="inline-flex items-center gap-1 text-xs font-semibold text-forest hover:underline">
          <ArrowLeft className="h-3.5 w-3.5" /> Back Home
        </Link>
      </div>
      <Card className="w-full max-w-md p-6">
        <h1 className="text-2xl font-extrabold text-charcoal dark:text-white">Sign in to RythuSaarathi</h1>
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

        <div className="mt-6 rounded-xl border border-amber-200 bg-amber-50/70 p-3.5 dark:border-amber-900 dark:bg-amber-950/30">
          <p className="text-[11px] font-bold uppercase tracking-wide text-amberwarm">Demo Accounts (Password: DemoUser@2026)</p>
          <div className="mt-2 grid grid-cols-1 gap-1.5 sm:grid-cols-2">
            {DEMO_ACCOUNTS.map((acc) => (
              <button
                key={acc.id}
                type="button"
                onClick={() => {
                  setValue('identifier', acc.id);
                  setValue('password', 'DemoUser@2026');
                }}
                className="rounded-lg border border-amber-300/70 bg-white px-2.5 py-1.5 text-left text-[11px] font-semibold text-charcoal hover:bg-amber-100/60 dark:border-amber-800 dark:bg-[#13201b] dark:text-slate-200"
              >
                {acc.role}
              </button>
            ))}
          </div>
        </div>

        <p className="mt-5 text-center text-xs text-slate-600 dark:text-slate-400">
          New to RythuSaarathi?{' '}
          <Link to="/register" className="font-bold text-forest hover:underline">Create an account</Link>
        </p>
      </Card>
    </div>
  );
};

export const RegisterPage: React.FC = () => {
  const { register: registerUser, pushToast } = useApp();
  const navigate = useNavigate();
  const [err, setErr] = useState('');
  const {
    register,
    handleSubmit,
    watch,
    formState: { errors, isSubmitting },
  } = useForm<z.infer<typeof registerSchema>>({
    resolver: zodResolver(registerSchema),
    defaultValues: { role: 'farmer', preferred_language: 'te', district: 'Guntur', consent_granted: true },
  });
  const role = watch('role');

  const onSubmit = async (vals: z.infer<typeof registerSchema>) => {
    setErr('');
    try {
      const user = await registerUser({ ...vals, email: vals.email || null });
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
        <h1 className="text-2xl font-extrabold text-charcoal dark:text-white">Create RythuSaarathi Account</h1>
        <p className="mt-1 text-sm text-slate-500">Join as a farmer, buyer (requires admin verification), or FPO coordinator.</p>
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
          {role === 'buyer' && (
            <div className="sm:col-span-2">
              <label className="mb-1 block text-xs font-bold uppercase text-slate-600">Business Name</label>
              <input {...register('business_name')} className="w-full rounded-xl border border-sage-light px-3 py-2 text-sm dark:border-emerald-800 dark:bg-[#0e1714]" />
            </div>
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
            <span>I consent to RythuSaarathi storing my profile and contacting me regarding auctions I participate in (no unsolicited calls).</span>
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
