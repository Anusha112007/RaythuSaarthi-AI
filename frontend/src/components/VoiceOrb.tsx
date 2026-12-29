import React from 'react';
import { motion } from 'framer-motion';
import { Mic, Volume2, Loader2, Users, CheckCircle2, AlertCircle, PhoneCall } from 'lucide-react';

export type AgentStage =
  | 'idle'
  | 'connecting'
  | 'listening'
  | 'processing'
  | 'speaking'
  | 'waiting_for_confirmation'
  | 'contacting_buyers'
  | 'collecting_bids'
  | 'negotiating'
  | 'conference_ready'
  | 'conference_active'
  | 'deal_confirmed'
  | 'connection_failed';

export const STAGE_LABELS: Record<AgentStage, { en: string; te: string }> = {
  idle: { en: 'Ready to listen', te: 'మాట్లాడటానికి సిద్ధం' },
  connecting: { en: 'Connecting...', te: 'కనెక్ట్ అవుతోంది...' },
  listening: { en: 'Listening', te: 'వింటున్నాను' },
  processing: { en: 'Processing', te: 'అర్థం చేసుకుంటున్నాను' },
  speaking: { en: 'Speaking', te: 'మాట్లాడుతున్నాను' },
  waiting_for_confirmation: { en: 'Waiting for confirmation', te: 'నిర్ధారణ కోసం వేచి ఉన్నాను' },
  contacting_buyers: { en: 'Contacting buyers', te: 'కొనుగోలుదారులను సంప్రదిస్తున్నాను' },
  collecting_bids: { en: 'Collecting bids', te: 'ధరలను సేకరిస్తున్నాను' },
  negotiating: { en: 'Negotiating', te: 'బేరసారాలు జరుగుతున్నాయి' },
  conference_ready: { en: 'Conference ready', te: 'కాన్ఫరెన్స్ సిద్ధం' },
  conference_active: { en: 'Conference active', te: 'కాన్ఫరెన్స్ నడుస్తోంది' },
  deal_confirmed: { en: 'Deal confirmed', te: 'ఒప్పందం నిర్ధారించబడింది' },
  connection_failed: { en: 'Connection failed', te: 'కనెక్షన్ విఫలమైంది' },
};

interface VoiceOrbProps {
  stage: AgentStage;
  audioLevel?: number; // Real RMS level 0..1 from AnalyserNode
  size?: 'md' | 'lg';
  interactive?: boolean;
  onClick?: () => void;
}

export const VoiceOrb: React.FC<VoiceOrbProps> = ({
  stage,
  audioLevel = 0,
  size = 'lg',
  interactive = false,
  onClick,
}) => {
  // Strictly drive scale from real audioLevel when listening/speaking — zero fake idle bouncing!
  const isAudioActive = (stage === 'listening' || stage === 'speaking' || stage === 'conference_active') && audioLevel > 0.02;
  const clamped = Math.min(1, Math.max(0, audioLevel));
  const coreScale = isAudioActive ? 1 + clamped * 0.24 : 1;
  const haloScale = isAudioActive ? 1.12 + clamped * 0.55 : 1;

  const palette =
    stage === 'connection_failed'
      ? 'from-red-600 via-red-700 to-red-900 shadow-red-900/30'
      : stage === 'speaking' || stage === 'conference_active'
      ? 'from-amber-500 via-amber-600 to-emerald-800 shadow-amber-700/30'
      : stage === 'deal_confirmed'
      ? 'from-emerald-500 via-forest to-emerald-950 shadow-emerald-900/30'
      : 'from-emerald-600 via-forest to-[#0f3f21] shadow-emerald-950/35';

  const dim = size === 'lg' ? 'h-44 w-44 sm:h-52 sm:w-52' : 'h-32 w-32 sm:h-40 sm:w-40';
  const iconClass = size === 'lg' ? 'h-12 w-12 text-white' : 'h-9 w-9 text-white';

  const renderIcon = () => {
    if (stage === 'processing' || stage === 'connecting') return <Loader2 className={`${iconClass} animate-spin`} />;
    if (stage === 'speaking') return <Volume2 className={iconClass} />;
    if (stage === 'contacting_buyers' || stage === 'collecting_bids' || stage === 'conference_active' || stage === 'conference_ready') return <Users className={iconClass} />;
    if (stage === 'deal_confirmed') return <CheckCircle2 className={iconClass} />;
    if (stage === 'connection_failed') return <AlertCircle className={iconClass} />;
    if (stage === 'negotiating') return <PhoneCall className={iconClass} />;
    return <Mic className={iconClass} />;
  };

  return (
    <div className="relative flex items-center justify-center">
      {/* Real audio-driven outer halo */}
      <motion.div
        animate={{
          scale: haloScale,
          opacity: isAudioActive ? 0.25 + clamped * 0.45 : stage === 'processing' ? 0.2 : 0.08,
        }}
        transition={{ duration: 0.09, ease: 'linear' }}
        className={`absolute ${dim} rounded-full ${
          stage === 'connection_failed'
            ? 'bg-red-500'
            : stage === 'speaking'
            ? 'bg-amber-400'
            : 'bg-emerald-500'
        } blur-2xl`}
      />
      <motion.div
        animate={{
          scale: isAudioActive ? 1.06 + clamped * 0.28 : 1,
          opacity: isAudioActive ? 0.45 : 0.14,
        }}
        transition={{ duration: 0.09, ease: 'linear' }}
        className={`absolute ${dim} rounded-full border border-emerald-500/40 dark:border-emerald-400/30`}
      />
      {/* Core Orb */}
      <motion.button
        type="button"
        onClick={onClick}
        disabled={!interactive}
        animate={{ scale: coreScale }}
        transition={{ duration: 0.08, ease: 'linear' }}
        aria-label={STAGE_LABELS[stage].en}
        className={`relative z-10 flex ${dim} items-center justify-center rounded-full bg-gradient-to-br ${palette} shadow-2xl ring-1 ring-white/25 transition-opacity ${
          interactive ? 'cursor-pointer hover:brightness-110 active:scale-95' : 'cursor-default'
        }`}
      >
        <div className="flex h-full w-full flex-col items-center justify-center gap-2 rounded-full bg-[radial-gradient(circle_at_30%_25%,rgba(255,255,255,0.22),transparent_55%)]">
          {renderIcon()}
        </div>
      </motion.button>
    </div>
  );
};

export const AudioWaveformBars: React.FC<{ level: number; active: boolean; barCount?: number }> = ({
  level,
  active,
  barCount = 24,
}) => (
  <div className="flex h-12 items-center justify-center gap-1" aria-hidden="true">
    {Array.from({ length: barCount }).map((_, i) => {
      const centerDist = Math.abs(i - (barCount - 1) / 2) / ((barCount - 1) / 2);
      const shaped = Math.max(0, 1 - centerDist * 0.72);
      const heightPx = active ? Math.max(6, Math.round(6 + level * 42 * shaped * (0.7 + ((i * 13) % 5) * 0.1))) : 5;
      return (
        <span
          key={i}
          className={`w-1 rounded-full transition-[height] duration-75 ${
            active && level > 0.02 ? 'bg-forest dark:bg-emerald-400' : 'bg-sage/40 dark:bg-emerald-900'
          }`}
          style={{ height: `${heightPx}px` }}
        />
      );
    })}
  </div>
);
