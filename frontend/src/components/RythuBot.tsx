import React from 'react';

export type RythuBotVoiceState =
  | 'greeting'
  | 'idle'
  | 'listening'
  | 'thinking'
  | 'speaking'
  | 'searching_buyers'
  | 'buyers_found'
  | 'sending_proposal'
  | 'bid_received'
  | 'connecting_call'
  | 'negotiating'
  | 'deal_confirmed'
  | 'error'
  // Convenience aliases matching existing voice stage names
  | 'searching'
  | 'connecting'
  | 'success'
  | 'verified';

export type RythuBotRoleVariant = 'farmer' | 'buyer' | 'fpo' | 'broker';

export type RythuBotSize = 'xs' | 'sm' | 'md' | 'lg' | 'xl';

const SIZE_MAP: Record<RythuBotSize, string> = {
  xs: 'h-12 w-12',
  sm: 'h-20 w-20',
  md: 'h-32 w-32',
  lg: 'h-48 w-48 sm:h-52 sm:w-52',
  xl: 'h-60 w-60 sm:h-72 sm:w-72',
};

function normalizeState(s: RythuBotVoiceState) {
  if (s === 'searching') return 'searching_buyers';
  if (s === 'connecting') return 'connecting_call';
  if (s === 'success' || s === 'verified') return 'deal_confirmed';
  return s;
}

/**
 * Lightweight animation wrapper that reacts strictly to real voice/backend state
 * and respects prefers-reduced-motion automatically via index.css.
 */
export const RythuBotAnimation: React.FC<{
  state: RythuBotVoiceState;
  className?: string;
  children: React.ReactNode;
}> = ({ state, className = '', children }) => {
  const s = normalizeState(state);
  const animClass =
    s === 'deal_confirmed' || s === 'bid_received' || s === 'buyers_found'
      ? 'animate-rythu-hop'
      : s === 'thinking' || s === 'searching_buyers'
      ? 'animate-rythu-think'
      : s === 'error'
      ? ''
      : 'animate-rythu-bob';

  return <div className={`inline-flex items-center justify-center ${animClass} ${className}`}>{children}</div>;
};

export interface RythuBotCharacterProps {
  state?: RythuBotVoiceState;
  variant?: RythuBotRoleVariant;
  audioLevel?: number; // Real RMS 0..1 when listening/speaking
  size?: RythuBotSize;
  badgeCount?: number; // Real matching buyer count (buyers_found) — never fabricated!
  className?: string;
}

/**
 * RythuBot — Original Indian agricultural AI robot mascot for RythuSaarathi AI.
 * Consistent rounded green robotic body, golden-yellow traditional farming hat
 * with swaying green sprout, dark digital face display, expressive cyan eyes,
 * animated speech mouth, chest crop emblem, and role-specific accessories.
 */
export const RythuBotCharacter: React.FC<RythuBotCharacterProps> = ({
  state = 'idle',
  variant = 'farmer',
  audioLevel = 0,
  size = 'lg',
  badgeCount,
  className = '',
}) => {
  const s = normalizeState(state);
  const clamped = Math.min(1, Math.max(0, audioLevel));

  // Cohesive agricultural robot palette — same robot across all variants!
  const bodyGreen = '#76B947';
  const bodyShade = '#367C39';
  const bodyHighlight = '#9AD26B';
  const hatYellow = '#F4C95D';
  const hatRib = '#D1A232';
  const visorBg = '#15251F';
  const eyeCyan = s === 'error' ? '#F4C95D' : '#69C9E8';

  // Role-specific accent trim (subtle so character stays unmistakably RythuBot)
  const roleAccent =
    variant === 'buyer'
      ? '#69C9E8' // Sky Blue
      : variant === 'fpo'
      ? '#E88B59' // Terracotta
      : variant === 'broker'
      ? '#367C39' // Leaf Green
      : '#E88B59'; // Warm terracotta hat ribbon on Farmer RythuBot

  const roleAccentSoft =
    variant === 'buyer'
      ? '#E6F6FC'
      : variant === 'fpo'
      ? '#FDEEE5'
      : variant === 'broker'
      ? '#DCEFD8'
      : '#E8F2DC';

  const hasHeadset = variant === 'broker' || s === 'connecting_call';
  const isListening = s === 'listening';
  const isSpeaking = s === 'speaking';
  const isHappyEyes = s === 'deal_confirmed' || s === 'buyers_found' || s === 'bid_received';
  const mouthOpenH = isSpeaking ? Math.max(4, Math.round(4 + clamped * 11)) : 0;

  return (
    <div
      className={`relative inline-flex items-center justify-center select-none ${SIZE_MAP[size]} ${className}`}
      role="img"
      aria-label={`RythuSaarathi (${variant}, ${s.replace(/_/g, ' ')})`}
    >
      <RythuBotAnimation state={s} className="h-full w-full">
        <svg
          viewBox="0 0 200 220"
          fill="none"
          xmlns="http://www.w3.org/2000/svg"
          className="h-full w-full overflow-visible"
        >
          {/* Soft ground shadow */}
          <ellipse cx="100" cy="206" rx="46" ry="8" fill="#D4E3C3" opacity="0.7" />

          {/* Real audio-reactive aura ring ONLY when listening or speaking */}
          {(isListening || isSpeaking) && (
            <circle
              cx="100"
              cy="92"
              r={58 + clamped * 14}
              fill={isSpeaking ? '#69C9E8' : '#76B947'}
              opacity={0.14 + clamped * 0.16}
            />
          )}

          {/* Subtle celebration sparkles (deal_confirmed ONLY) */}
          {s === 'deal_confirmed' && (
            <g className="animate-rythu-sparkle">
              <path d="M26 52l3-8 3 8 8 3-8 3-3 8-3-8-8-3 8-3Z" fill="#F4C95D" />
              <path d="M168 46l2.5-6.5 2.5 6.5 6.5 2.5-6.5 2.5-2.5 6.5-2.5-6.5-6.5-2.5 6.5-2.5Z" fill="#76B947" />
              <circle cx="42" cy="30" r="4" fill="#E88B59" />
              <circle cx="158" cy="32" r="3.5" fill="#69C9E8" />
            </g>
          )}

          {/* Rounded Legs & Feet */}
          <g>
            {/* Left leg */}
            <rect x="74" y="170" width="18" height="22" rx="8" fill={bodyGreen} stroke={bodyShade} strokeWidth="3.5" />
            <rect x="66" y="186" width="30" height="16" rx="8" fill={bodyShade} />
            <rect x="71" y="189" width="14" height="4" rx="2" fill="#5A9532" opacity="0.8" />
            {/* Right leg */}
            <rect x="108" y="170" width="18" height="22" rx="8" fill={bodyGreen} stroke={bodyShade} strokeWidth="3.5" />
            <rect x="104" y="186" width="30" height="16" rx="8" fill={bodyShade} />
            <rect x="109" y="189" width="14" height="4" rx="2" fill="#5A9532" opacity="0.8" />
          </g>

          {/* Left Arm (waves in greeting!) */}
          <g className={s === 'greeting' ? 'animate-rythu-wave' : ''}>
            <rect x="33" y="122" width="22" height="40" rx="11" fill={bodyGreen} stroke={bodyShade} strokeWidth="3.5" transform="rotate(14 44 128)" />
            <circle cx="38" cy="158" r="10.5" fill={roleAccentSoft} stroke={bodyShade} strokeWidth="3.5" />
            {/* Subtle robotic knuckle detail */}
            <circle cx="38" cy="158" r="3.5" fill={roleAccent} />
          </g>

          {/* Rounded Robotic Torso */}
          <g>
            <rect x="56" y="114" width="88" height="62" rx="24" fill={bodyGreen} stroke={bodyShade} strokeWidth="4" />
            {/* Top collar trim */}
            <rect x="72" y="114" width="56" height="8" rx="4" fill={roleAccent} />
            {/* Soft white/cream chest screen plate */}
            <rect x="72" y="128" width="56" height="36" rx="14" fill="#FFFFFF" stroke={bodyShade} strokeWidth="2.5" />

            {/* Chest emblem — varies cleanly by role */}
            {variant === 'buyer' ? (
              <g>
                {/* Procurement basket / produce crate */}
                <path d="M88 144h24l-3 12H91l-3-12Z" fill="#69C9E8" stroke="#3FA3C6" strokeWidth="2" strokeLinejoin="round" />
                <path d="M93 144l4-7m10 7l-4-7" stroke="#367C39" strokeWidth="2.2" strokeLinecap="round" />
                <circle cx="96" cy="141" r="2.5" fill="#E88B59" />
                <circle cx="104" cy="141" r="2.5" fill="#F4C95D" />
              </g>
            ) : variant === 'fpo' ? (
              <g>
                {/* Collective farmer group / triple leaf emblem */}
                <circle cx="100" cy="141" r="4.5" fill="#E88B59" />
                <circle cx="88" cy="145" r="3.5" fill="#76B947" />
                <circle cx="112" cy="145" r="3.5" fill="#F4C95D" />
                <path d="M82 155c2-4 10-4 12 0m4-2c2-5 10-5 12 0m4 2c2-4 10-4 12 0" stroke="#367C39" strokeWidth="2.4" strokeLinecap="round" />
              </g>
            ) : variant === 'broker' ? (
              <g>
                {/* Balance / fair-trade diamond leaf */}
                <path d="M100 135l10 11-10 11-10-11 10-11Z" fill="#E8F2DC" stroke="#367C39" strokeWidth="2.2" strokeLinejoin="round" />
                <path d="M94 146c3-4 9-4 12 0-3 4-9 4-12 0Z" fill="#76B947" />
              </g>
            ) : (
              <g>
                {/* Signature leaf / sprout emblem */}
                <path d="M100 156v-14" stroke="#367C39" strokeWidth="2.8" strokeLinecap="round" />
                <path d="M100 146c-8-1-12-7-10-12 6 0 11 5 10 12Z" fill="#76B947" />
                <path d="M100 146c8-1 12-7 10-12-6 0-11 5-10 12Z" fill="#367C39" />
              </g>
            )}

            {/* Chest sheen */}
            <path d="M65 126c0-4 3-7 7-7h4" stroke="#FFFFFF" strokeWidth="3" strokeLinecap="round" opacity="0.45" />
          </g>

          {/* Right Arm (adapts to thinking, searching, negotiating, sending) */}
          <g>
            {s === 'thinking' ? (
              <g>
                <rect x="142" y="102" width="20" height="36" rx="10" fill={bodyGreen} stroke={bodyShade} strokeWidth="3.5" transform="rotate(36 150 118)" />
                <circle cx="136" cy="106" r="10" fill={roleAccentSoft} stroke={bodyShade} strokeWidth="3.5" />
              </g>
            ) : (
              <g>
                <rect x="145" y="122" width="22" height="40" rx="11" fill={bodyGreen} stroke={bodyShade} strokeWidth="3.5" transform="rotate(-14 156 128)" />
                <circle cx="162" cy="158" r="10.5" fill={roleAccentSoft} stroke={bodyShade} strokeWidth="3.5" />
                <circle cx="162" cy="158" r="3.5" fill={roleAccent} />
              </g>
            )}
          </g>

          {/* HEAD GROUP (slight tilt while listening!) */}
          <g className={isListening ? 'animate-rythu-listen' : ''}>
            {/* Neck connector */}
            <rect x="86" y="104" width="28" height="14" rx="5" fill={bodyShade} />

            {/* Side ear hubs / Communication headset */}
            <rect x="40" y="74" width="14" height="24" rx="7" fill={roleAccent} stroke={bodyShade} strokeWidth="3" />
            <rect x="146" y="74" width="14" height="24" rx="7" fill={roleAccent} stroke={bodyShade} strokeWidth="3" />

            {/* Head shell */}
            <rect x="50" y="54" width="100" height="58" rx="26" fill={bodyGreen} stroke={bodyShade} strokeWidth="4" />
            {/* Head top subtle sheen */}
            <path d="M68 62h64" stroke={bodyHighlight} strokeWidth="4" strokeLinecap="round" opacity="0.6" />

            {/* Dark Digital Face Visor Display */}
            <rect x="61" y="64" width="78" height="39" rx="16" fill={visorBg} stroke="#283B2A" strokeWidth="2.5" />
            {/* Tiny visor reflection */}
            <path d="M70 72c6-3 14-3 18-3" stroke="#69C9E8" strokeWidth="2" strokeLinecap="round" opacity="0.28" />

            {/* Expressive Digital Cyan Eyes */}
            <g className={isHappyEyes ? '' : 'animate-rythu-blink'}>
              {isHappyEyes ? (
                <>
                  <path d="M76 83c3-6 11-6 14 0" stroke={eyeCyan} strokeWidth="4.2" strokeLinecap="round" />
                  <path d="M110 83c3-6 11-6 14 0" stroke={eyeCyan} strokeWidth="4.2" strokeLinecap="round" />
                </>
              ) : s === 'error' ? (
                <>
                  <ellipse cx="83" cy="82" rx="5.5" ry="6.5" fill={eyeCyan} />
                  <ellipse cx="117" cy="82" rx="5.5" ry="6.5" fill={eyeCyan} />
                  <path d="M75 73l14 4M125 73l-14 4" stroke="#F4C95D" strokeWidth="2.5" strokeLinecap="round" />
                </>
              ) : (
                <>
                  <ellipse
                    cx={s === 'searching_buyers' ? 85 : 83}
                    cy={s === 'thinking' ? 79 : 81}
                    rx="6.2"
                    ry="7.8"
                    fill={eyeCyan}
                  />
                  <ellipse
                    cx={s === 'searching_buyers' ? 119 : 117}
                    cy={s === 'thinking' ? 79 : 81}
                    rx="6.2"
                    ry="7.8"
                    fill={eyeCyan}
                  />
                  <circle cx={s === 'searching_buyers' ? 87 : 85} cy={s === 'thinking' ? 76.5 : 78} r="2.2" fill="#FFFFFF" />
                  <circle cx={s === 'searching_buyers' ? 121 : 119} cy={s === 'thinking' ? 76.5 : 78} r="2.2" fill="#FFFFFF" />
                </>
              )}
            </g>

            {/* Friendly Digital Mouth (audio-reactive when speaking!) */}
            {isSpeaking ? (
              <rect
                x="89"
                y={90 - mouthOpenH / 2 + 2}
                width="22"
                height={mouthOpenH}
                rx={mouthOpenH / 2}
                fill="#69C9E8"
              />
            ) : s === 'error' ? (
              <path d="M90 95c5-4 15-4 20 0" stroke="#F4C95D" strokeWidth="3" strokeLinecap="round" />
            ) : s === 'thinking' ? (
              <path d="M93 93h14" stroke={eyeCyan} strokeWidth="3" strokeLinecap="round" />
            ) : isListening ? (
              <ellipse cx="100" cy="93" rx="5.5" ry={3.5 + clamped * 3} fill={eyeCyan} />
            ) : (
              <path d="M89 91c4.5 5 17.5 5 22 0" stroke={eyeCyan} strokeWidth="3.2" strokeLinecap="round" />
            )}

            {/* Broker / Connecting Communication Headset Boom */}
            {hasHeadset && (
              <g>
                <path d="M46 78c0-28 108-28 108 0" stroke="#283B2A" strokeWidth="4.5" fill="none" strokeLinecap="round" opacity="0.22" />
                <path d="M153 90c-4 14-18 16-36 12" stroke="#283B2A" strokeWidth="3.5" fill="none" strokeLinecap="round" />
                <circle cx="115" cy="101.5" r="4.5" fill="#69C9E8" stroke="#283B2A" strokeWidth="2" />
              </g>
            )}

            {/* GOLDEN-YELLOW TRADITIONAL FARMING HAT */}
            <g>
              {/* Hat back brim shadow */}
              <ellipse cx="100" cy="58" rx="66" ry="12" fill={hatRib} />
              {/* Hat main conical woven body */}
              <path
                d="M34 56C44 31 74 22 100 22c26 0 56 9 66 34-18 7-42 10-66 10s-48-3-66-10Z"
                fill={hatYellow}
                stroke={bodyShade}
                strokeWidth="3.5"
                strokeLinejoin="round"
              />
              {/* Woven straw ribs */}
              <path d="M100 23c-14 10-28 22-36 39" stroke={hatRib} strokeWidth="2.2" opacity="0.55" />
              <path d="M100 23c14 10 28 22 36 39" stroke={hatRib} strokeWidth="2.2" opacity="0.55" />
              <path d="M100 23v41" stroke={hatRib} strokeWidth="2.2" opacity="0.45" />
              {/* Hat band ribbon matching role accent */}
              <path d="M52 50c15 5 32 7 48 7s33-2 48-7" stroke={roleAccent} strokeWidth="6" strokeLinecap="round" />
            </g>

            {/* Small Green Sprout growing from top of the hat */}
            <g className="animate-rythu-leaf">
              <path d="M100 24v-11" stroke={bodyShade} strokeWidth="3.5" strokeLinecap="round" />
              <path d="M100 15C90 12 85 4 90 1c6 2 11 8 10 14Z" fill="#76B947" stroke={bodyShade} strokeWidth="2" />
              <path d="M100 15c10-3 15-11 10-14-6 2-11 8-10 14Z" fill="#9AD26B" stroke={bodyShade} strokeWidth="2" />
            </g>
          </g>

          {/* STATE-SPECIFIC ACCESSORIES */}
          {s === 'searching_buyers' && (
            <g className="animate-rythu-search">
              <circle cx="152" cy="138" r="15" fill="#E6F6FC" stroke="#367C39" strokeWidth="4" />
              <circle cx="147" cy="133" r="4" fill="#FFFFFF" opacity="0.7" />
              <path d="M163 149l11 11" stroke="#367C39" strokeWidth="5.5" strokeLinecap="round" />
            </g>
          )}

          {s === 'negotiating' && (
            <g>
              <rect x="148" y="128" width="28" height="36" rx="5" fill="#FFF9EC" stroke="#367C39" strokeWidth="3" />
              <rect x="155" y="124" width="14" height="7" rx="3" fill="#F4C95D" stroke="#367C39" strokeWidth="2" />
              <path d="M154 140h16M154 147h12M154 154h14" stroke="#76B947" strokeWidth="2.5" strokeLinecap="round" />
            </g>
          )}

          {s === 'sending_proposal' && (
            <g className="animate-rythu-send">
              <path d="M148 112l30-16-12 28-6-10-12-2Z" fill="#69C9E8" stroke="#283B2A" strokeWidth="2.5" strokeLinejoin="round" />
            </g>
          )}

          {s === 'connecting_call' && (
            <g>
              <path d="M166 76c6 6 6 18 0 24" stroke="#69C9E8" strokeWidth="3.5" strokeLinecap="round" />
              <path d="M174 70c10 10 10 26 0 36" stroke="#69C9E8" strokeWidth="3" strokeLinecap="round" opacity="0.65" />
            </g>
          )}

          {s === 'thinking' && (
            <g>
              <circle cx="158" cy="58" r="4" fill="#F4C95D" stroke="#367C39" strokeWidth="2" />
              <circle cx="169" cy="46" r="5.5" fill="#FFF9EC" stroke="#367C39" strokeWidth="2" />
            </g>
          )}

          {s === 'bid_received' && (
            <g>
              <circle cx="162" cy="54" r="14" fill="#F4C95D" stroke="#367C39" strokeWidth="3" />
              <text x="162" y="59" textAnchor="middle" fontSize="14" fontWeight="800" fill="#283B2A">₹</text>
            </g>
          )}

          {s === 'buyers_found' && typeof badgeCount === 'number' && badgeCount > 0 && (
            <g>
              <rect x="142" y="42" width="38" height="26" rx="13" fill="#367C39" stroke="#FFFFFF" strokeWidth="2.5" />
              <text x="161" y="60" textAnchor="middle" fontSize="14" fontWeight="800" fill="#FFF9EC">{badgeCount}</text>
            </g>
          )}

          {s === 'error' && (
            <g>
              <circle cx="162" cy="54" r="13" fill="#E88B59" stroke="#FFFFFF" strokeWidth="2.5" />
              <text x="162" y="59" textAnchor="middle" fontSize="15" fontWeight="800" fill="#FFFFFF">!</text>
            </g>
          )}
        </svg>
      </RythuBotAnimation>
    </div>
  );
};

/** Warm-cream rounded speech bubble paired with RythuBot. */
export const RythuBotSpeechBubble: React.FC<{
  badgeLabel?: string;
  badgeClass?: string;
  extraBadge?: React.ReactNode;
  children: React.ReactNode;
  className?: string;
}> = ({ badgeLabel, badgeClass = 'bg-[#E8F2DC] text-[#367C39]', extraBadge, children, className = '' }) => (
  <div className={`relative rounded-3xl border-2 border-[#D4E3C3] bg-white p-5 shadow-tactile sm:speech-bubble-left sm:p-6 ${className}`}>
    {(badgeLabel || extraBadge) && (
      <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
        {badgeLabel && (
          <span className={`rounded-full px-3 py-0.5 text-xs font-extrabold ${badgeClass}`}>
            {badgeLabel}
          </span>
        )}
        {extraBadge}
      </div>
    )}
    {children}
  </div>
);

/** Reusable empty state featuring a compact, contextual RythuBot pose. */
export const RythuBotEmptyState: React.FC<{
  title: string;
  description: string;
  state?: RythuBotVoiceState;
  variant?: RythuBotRoleVariant;
  action?: React.ReactNode;
}> = ({ title, description, state = 'idle', variant = 'farmer', action }) => (
  <div className="flex flex-col items-center justify-center rounded-3xl border-2 border-dashed border-[#D4E3C3] bg-[#FFF9EC] px-6 py-10 text-center">
    <RythuBotCharacter state={state} variant={variant} size="sm" />
    <h3 className="mt-3 font-display text-lg font-bold text-[#283B2A]">{title}</h3>
    <p className="mt-1 max-w-md text-sm font-semibold text-[#5F705D]">{description}</p>
    {action && <div className="mt-4">{action}</div>}
  </div>
);

/** Brief tasteful celebration banner — render ONLY after actual mutual confirmation. */
export const RythuBotCelebration: React.FC<{
  title: string;
  subtitle?: string;
  variant?: RythuBotRoleVariant;
  children?: React.ReactNode;
}> = ({ title, subtitle, variant = 'broker', children }) => (
  <div className="flex flex-col items-center gap-3 rounded-2xl border-2 border-[#76B947] bg-[#E8F2DC] p-4 text-center sm:flex-row sm:text-left">
    <RythuBotCharacter state="deal_confirmed" variant={variant} size="sm" className="shrink-0" />
    <div className="min-w-0 flex-1">
      <h3 className="font-display text-base font-bold text-[#283B2A]">{title}</h3>
      {subtitle && <p className="mt-0.5 text-xs font-semibold text-[#367C39]">{subtitle}</p>}
      {children && <div className="mt-2">{children}</div>}
    </div>
  </div>
);
