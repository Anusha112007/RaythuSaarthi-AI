import React from 'react';
import { Sprout, X } from 'lucide-react';
import { statusColor } from '../services/api';

export const BrandLogo: React.FC<{ compact?: boolean }> = ({ compact = false }) => (
  <span className="inline-flex items-center gap-2.5 select-none">
    <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-forest text-white shadow-sm">
      <Sprout className="h-5 w-5" />
    </span>
    {!compact && (
      <span className="flex flex-col leading-tight">
        <span className="text-base font-extrabold tracking-tight text-charcoal dark:text-white">
          Rythu<span className="text-forest dark:text-emerald-400">Bid AI</span>
        </span>
        <span className="text-[10px] font-medium tracking-wide text-sage-dark dark:text-sage telugu-text">
          రైతుబిడ్ AI బ్రోకర్
        </span>
      </span>
    )}
  </span>
);

export const StatusBadge: React.FC<{ status: string }> = ({ status }) => (
  <span className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-[11px] font-semibold uppercase tracking-wide whitespace-nowrap ${statusColor(status)}`}>
    {status.replace(/_/g, ' ')}
  </span>
);

export const Card: React.FC<React.HTMLAttributes<HTMLDivElement>> = ({ className = '', children, ...rest }) => (
  <div
    className={`rounded-2xl border border-sage-light/80 bg-white p-5 shadow-sm dark:border-emerald-900/50 dark:bg-[#13201b] ${className}`}
    {...rest}
  >
    {children}
  </div>
);

export const Button: React.FC<
  React.ButtonHTMLAttributes<HTMLButtonElement> & {
    variant?: 'primary' | 'secondary' | 'outline' | 'amber' | 'danger' | 'ghost';
    size?: 'sm' | 'md' | 'lg';
  }
> = ({ variant = 'primary', size = 'md', className = '', type = 'button', ...props }) => {
  const variants: Record<string, string> = {
    primary: 'bg-forest text-white hover:bg-forest-dark shadow-sm disabled:opacity-50',
    secondary: 'bg-forest-soft text-forest hover:bg-emerald-100 dark:bg-emerald-950 dark:text-emerald-300 dark:hover:bg-emerald-900',
    outline: 'border border-sage text-charcoal hover:bg-sage-light/30 dark:border-emerald-800 dark:text-slate-100 dark:hover:bg-emerald-950/60',
    amber: 'bg-amberwarm text-white hover:bg-amber-700 shadow-sm',
    danger: 'bg-red-600 text-white hover:bg-red-700',
    ghost: 'text-charcoal hover:bg-sage-light/30 dark:text-slate-200 dark:hover:bg-emerald-950/50',
  };
  const sizes: Record<string, string> = {
    sm: 'px-3 py-1.5 text-xs rounded-lg',
    md: 'px-4 py-2.5 text-sm rounded-xl',
    lg: 'px-6 py-3.5 text-base rounded-xl',
  };
  return (
    <button
      type={type}
      className={`inline-flex items-center justify-center gap-2 font-semibold transition-colors disabled:cursor-not-allowed ${variants[variant]} ${sizes[size]} ${className}`}
      {...props}
    />
  );
};

export const EmptyState: React.FC<{ icon: React.ReactNode; title: string; description: string; action?: React.ReactNode }> = ({
  icon,
  title,
  description,
  action,
}) => (
  <div className="flex flex-col items-center justify-center rounded-2xl border border-dashed border-sage/60 bg-white/60 px-6 py-12 text-center dark:border-emerald-900 dark:bg-[#13201b]/50">
    <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-2xl bg-forest-soft text-forest dark:bg-emerald-950 dark:text-emerald-300">
      {icon}
    </div>
    <h3 className="text-base font-bold text-charcoal dark:text-white">{title}</h3>
    <p className="mt-1 max-w-md text-sm text-slate-600 dark:text-slate-400">{description}</p>
    {action && <div className="mt-4">{action}</div>}
  </div>
);

export const SkeletonRow: React.FC<{ count?: number }> = ({ count = 3 }) => (
  <div className="space-y-3">
    {Array.from({ length: count }).map((_, i) => (
      <div key={i} className="h-16 animate-pulse rounded-xl bg-sage-light/40 dark:bg-emerald-950/60" />
    ))}
  </div>
);

export const Modal: React.FC<{
  open: boolean;
  onClose: () => void;
  title: string;
  children: React.ReactNode;
  maxWidth?: string;
}> = ({ open, onClose, title, children, maxWidth = 'max-w-lg' }) => {
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4 backdrop-blur-sm">
      <div className={`relative w-full ${maxWidth} max-h-[90vh] overflow-y-auto rounded-2xl border border-sage-light bg-white p-6 shadow-2xl dark:border-emerald-900 dark:bg-[#13201b]`}>
        <div className="mb-4 flex items-center justify-between gap-4 border-b border-sage-light/60 pb-3 dark:border-emerald-900">
          <h2 className="text-lg font-bold text-charcoal dark:text-white">{title}</h2>
          <button onClick={onClose} aria-label="Close modal" className="rounded-lg p-1.5 hover:bg-sage-light/40 dark:hover:bg-emerald-950">
            <X className="h-5 w-5" />
          </button>
        </div>
        {children}
      </div>
    </div>
  );
};

export const StatCard: React.FC<{
  label: string;
  value: string | number;
  sub?: string;
  icon: React.ReactNode;
  accent?: 'green' | 'amber' | 'slate';
}> = ({ label, value, sub, icon, accent = 'green' }) => {
  const iconBg =
    accent === 'amber'
      ? 'bg-amberwarm-soft text-amberwarm dark:bg-amber-950/60 dark:text-amber-300'
      : accent === 'slate'
      ? 'bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-200'
      : 'bg-forest-soft text-forest dark:bg-emerald-950 dark:text-emerald-300';
  return (
    <Card className="flex items-start justify-between gap-3">
      <div className="min-w-0">
        <p className="text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">{label}</p>
        <p className="mt-1.5 text-2xl font-extrabold text-charcoal tabular-nums dark:text-white">{value}</p>
        {sub && <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">{sub}</p>}
      </div>
      <div className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-xl ${iconBg}`}>{icon}</div>
    </Card>
  );
};
