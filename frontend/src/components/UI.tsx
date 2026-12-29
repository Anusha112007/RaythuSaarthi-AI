import React from 'react';
import { X } from 'lucide-react';
import { statusColor } from '../services/api';

/**
 * Original RythuSaarathi AI brand mark inspired by RythuBot:
 * golden-yellow farming hat with sprout + dark visor + glowing cyan eyes & friendly smile.
 */
export const RythuSaarathiMark: React.FC<{ className?: string; darkSurface?: boolean }> = ({
  className = 'h-10 w-10',
}) => (
  <svg
    viewBox="0 0 64 64"
    fill="none"
    xmlns="http://www.w3.org/2000/svg"
    className={`shrink-0 ${className}`}
    aria-hidden="true"
  >
    <rect width="64" height="64" rx="18" fill="#367C39" />
    <rect y="54" width="64" height="10" rx="5" fill="#275D29" />
    {/* Hat sprout */}
    <path d="M32 14c-1.8-5.2-7-6.5-10-4.2 1.6 4.5 6.4 6.2 10 4.2Z" fill="#76B947" />
    <path d="M32 14c1.8-5.2 7-6.5 10-4.2-1.6 4.5-6.4 6.2-10 4.2Z" fill="#A5DC6E" />
    {/* Golden farming hat */}
    <path d="M12 28c6-12 34-12 40 0l4 4H8l4-4Z" fill="#F4C95D" />
    <rect x="8" y="29" width="48" height="4" rx="2" fill="#D1A232" />
    <rect x="19" y="24.5" width="26" height="3.5" rx="1.75" fill="#E88B59" />
    {/* Robot head & digital visor */}
    <rect x="15" y="31" width="34" height="23" rx="11" fill="#76B947" />
    <rect x="19" y="35" width="26" height="15" rx="7" fill="#15251F" />
    <ellipse cx="26.5" cy="41.5" rx="2.6" ry="3.2" fill="#69C9E8" />
    <ellipse cx="37.5" cy="41.5" rx="2.6" ry="3.2" fill="#69C9E8" />
    <circle cx="27.4" cy="40.3" r="0.9" fill="#FFFFFF" />
    <circle cx="38.4" cy="40.3" r="0.9" fill="#FFFFFF" />
    <path d="M27.5 46.2c2.2 2 6.8 2 9 0" stroke="#69C9E8" strokeWidth="2.1" strokeLinecap="round" />
  </svg>
);

export const RythuBidMark = RythuSaarathiMark;

export const BrandLogo: React.FC<{ compact?: boolean; light?: boolean }> = ({ compact = false, light = false }) => (
  <span className="inline-flex items-center gap-2.5 select-none">
    <RythuSaarathiMark />
    {!compact && (
      <span className="flex flex-col leading-none">
        <span className="inline-flex items-center gap-1 font-display text-[19px] font-bold tracking-tight">
          <span className={light ? 'text-white' : 'text-[#367C39]'}>
            Rythu<span className={light ? 'text-[#F4C95D]' : 'text-[#E88B59]'}>Saarathi</span>
          </span>
          <span className={`rounded-md px-1.5 py-0.5 text-[10px] font-extrabold ${light ? 'bg-[#F4C95D] text-[#283B2A]' : 'bg-[#76B947] text-white'}`}>
            AI
          </span>
        </span>
        <span className={`mt-0.5 text-[10px] font-bold tracking-wide telugu-text ${light ? 'text-white/85' : 'text-[#5F705D]'}`}>
          రైతుసారథి AI • Voice Broker
        </span>
      </span>
    )}
  </span>
);

export const StatusBadge: React.FC<{ status: string }> = ({ status }) => (
  <span className={`inline-flex items-center gap-1.5 rounded-full border-2 px-3 py-0.5 text-[11px] font-extrabold capitalize tracking-wide whitespace-nowrap ${statusColor(status)}`}>
    <span className="h-1.5 w-1.5 rounded-full bg-current" aria-hidden="true" />
    {status.replace(/_/g, ' ').toLowerCase()}
  </span>
);

export const Card: React.FC<React.HTMLAttributes<HTMLDivElement>> = ({ className = '', children, ...rest }) => (
  <div
    className={`rounded-2xl border-2 border-[#D4E3C3] bg-white p-5 shadow-tactile transition-colors dark:border-[#2e4434] dark:bg-[#1e2e23] ${className}`}
    {...rest}
  >
    {children}
  </div>
);

/** Tactile agricultural 3D bottom-edge button with satisfying press-down motion. */
export const Button: React.FC<
  React.ButtonHTMLAttributes<HTMLButtonElement> & {
    variant?: 'primary' | 'secondary' | 'outline' | 'amber' | 'danger' | 'ghost' | 'lime' | 'blue' | 'purple' | 'leaf';
    size?: 'sm' | 'md' | 'lg';
  }
> = ({ variant = 'primary', size = 'md', className = '', type = 'button', ...props }) => {
  const variants: Record<string, string> = {
    primary: 'bg-[#76B947] border-b-[4px] border-[#5A9532] text-white hover:brightness-105 active:border-b-0 active:translate-y-[4px]',
    lime: 'bg-[#76B947] border-b-[4px] border-[#5A9532] text-white hover:brightness-105 active:border-b-0 active:translate-y-[4px]',
    leaf: 'bg-[#367C39] border-b-[4px] border-[#275D29] text-white hover:brightness-105 active:border-b-0 active:translate-y-[4px]',
    secondary: 'bg-[#69C9E8] border-b-[4px] border-[#3FA3C6] text-[#15251F] hover:brightness-105 active:border-b-0 active:translate-y-[4px]',
    blue: 'bg-[#69C9E8] border-b-[4px] border-[#3FA3C6] text-[#15251F] hover:brightness-105 active:border-b-0 active:translate-y-[4px]',
    purple: 'bg-[#E88B59] border-b-[4px] border-[#C46838] text-white hover:brightness-105 active:border-b-0 active:translate-y-[4px]',
    amber: 'bg-[#F4C95D] border-b-[4px] border-[#D1A232] text-[#283B2A] hover:brightness-105 active:border-b-0 active:translate-y-[4px]',
    outline: 'bg-white border-2 border-[#D4E3C3] border-b-[4px] text-[#283B2A] hover:bg-[#FFF9EC] active:border-b-2 active:translate-y-[2px] dark:bg-[#1e2e23] dark:border-[#395540] dark:text-white',
    danger: 'bg-[#D9534F] border-b-[4px] border-[#B53834] text-white hover:brightness-105 active:border-b-0 active:translate-y-[4px]',
    ghost: 'text-[#5F705D] hover:bg-[#E8F2DC] hover:text-[#283B2A] dark:text-slate-300 dark:hover:bg-white/10',
  };
  const sizes: Record<string, string> = {
    sm: 'px-3.5 py-2 text-xs rounded-xl min-h-[36px]',
    md: 'px-5 py-2.5 text-sm rounded-2xl min-h-[44px]',
    lg: 'px-7 py-3.5 text-base rounded-2xl min-h-[52px]',
  };
  return (
    <button
      type={type}
      className={`inline-flex items-center justify-center gap-2 font-extrabold tracking-wide transition-all disabled:cursor-not-allowed disabled:opacity-50 disabled:active:translate-y-0 ${variants[variant]} ${sizes[size]} ${className}`}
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
  <div className="flex flex-col items-center justify-center rounded-2xl border-2 border-dashed border-[#D4E3C3] bg-[#FFF9EC] px-6 py-12 text-center dark:border-[#395540] dark:bg-[#1e2e23]/60">
    <div className="mb-3 flex h-14 w-14 items-center justify-center rounded-2xl bg-[#E8F2DC] text-[#367C39]">
      {icon}
    </div>
    <h3 className="font-display text-lg font-bold text-[#283B2A] dark:text-white">{title}</h3>
    <p className="mt-1.5 max-w-md text-sm font-semibold text-[#5F705D] dark:text-slate-400">{description}</p>
    {action && <div className="mt-5">{action}</div>}
  </div>
);

export const SkeletonRow: React.FC<{ count?: number }> = ({ count = 3 }) => (
  <div className="space-y-3" aria-busy="true" aria-label="Loading">
    {Array.from({ length: count }).map((_, i) => (
      <div key={i} className="h-16 animate-pulse rounded-2xl bg-[#E8F2DC] dark:bg-[#233829]" />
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
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-[#15251F]/45 p-4 backdrop-blur-[2px]" role="dialog" aria-modal="true" aria-label={title}>
      <div className={`relative w-full ${maxWidth} max-h-[90vh] overflow-y-auto rounded-3xl border-2 border-[#D4E3C3] bg-white p-6 shadow-elevated dark:border-[#395540] dark:bg-[#1e2e23]`}>
        <div className="mb-4 flex items-center justify-between gap-4 border-b-2 border-[#E8F2DC] pb-3 dark:border-[#2e4434]">
          <h2 className="font-display text-xl font-bold text-[#283B2A] dark:text-white">{title}</h2>
          <button onClick={onClose} aria-label="Close modal" className="rounded-xl p-1.5 text-[#5F705D] hover:bg-[#FFF9EC] hover:text-[#283B2A]">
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
  accent?: 'green' | 'amber' | 'slate' | 'blue' | 'purple';
}> = ({ label, value, sub, icon, accent = 'green' }) => {
  const iconBg =
    accent === 'amber'
      ? 'bg-[#FFF6DC] text-[#C48E19]'
      : accent === 'blue'
      ? 'bg-[#E6F6FC] text-[#2881A1]'
      : accent === 'purple'
      ? 'bg-[#FDEEE5] text-[#C46838]'
      : accent === 'slate'
      ? 'bg-[#F2F4EE] text-[#283B2A]'
      : 'bg-[#E8F2DC] text-[#367C39]';
  return (
    <Card className="flex items-start justify-between gap-3">
      <div className="min-w-0">
        <p className="text-xs font-extrabold text-[#5F705D] dark:text-slate-400">{label}</p>
        <p className="mt-1 font-display text-3xl font-bold text-[#283B2A] tabular-nums dark:text-white">{value}</p>
        {sub && <p className="mt-0.5 text-xs font-semibold text-[#5F705D]">{sub}</p>}
      </div>
      <div className={`flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl ${iconBg}`}>
        {icon}
      </div>
    </Card>
  );
};
