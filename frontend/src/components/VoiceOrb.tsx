import React from 'react';
import { RythuBotCharacter, RythuBotRoleVariant, RythuBotVoiceState } from './RythuBot';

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
  idle: { en: 'Tap to talk to RythuSaarathi', te: 'రైతుసారథితో మాట్లాడటానికి నొక్కండి' },
  connecting: { en: 'Getting ready...', te: 'సిద్ధమవుతున్నాను...' },
  listening: { en: 'I am listening!', te: 'నేను వింటున్నాను!' },
  processing: { en: 'Thinking...', te: 'ఆలోచిస్తున్నాను...' },
  speaking: { en: 'Speaking...', te: 'మాట్లాడుతున్నాను...' },
  waiting_for_confirmation: { en: 'Please confirm details', te: 'దయచేసి వివరాలను నిర్ధారించండి' },
  contacting_buyers: { en: 'Finding matching buyers...', te: 'కొనుగోలుదారులను వెతుకుతున్నాను...' },
  collecting_bids: { en: 'Checking buyer offers!', te: 'ధరలను చూస్తున్నాను!' },
  negotiating: { en: 'Mediating terms', te: 'బేరసారాలు జరుగుతున్నాయి' },
  conference_ready: { en: 'Call room ready!', te: 'కాల్ రూమ్ సిద్ధం!' },
  conference_active: { en: 'In 3-way call', te: 'కాల్‌లో ఉన్నాము' },
  deal_confirmed: { en: 'Deal confirmed!', te: 'ఒప్పందం పూర్తయింది!' },
  connection_failed: { en: 'Oops! Try again', te: 'మళ్ళీ ప్రయత్నించండి' },
};

function stageToState(stage: AgentStage): RythuBotVoiceState {
  switch (stage) {
    case 'listening': return 'listening';
    case 'processing': return 'thinking';
    case 'connecting': return 'connecting_call';
    case 'speaking': return 'speaking';
    case 'contacting_buyers': return 'searching_buyers';
    case 'collecting_bids': return 'bid_received';
    case 'negotiating': return 'negotiating';
    case 'deal_confirmed': return 'deal_confirmed';
    case 'connection_failed': return 'error';
    case 'conference_ready':
    case 'conference_active': return 'connecting_call';
    default: return 'idle';
  }
}

interface VoiceOrbProps {
  stage: AgentStage;
  audioLevel?: number;
  size?: 'sm' | 'md' | 'lg';
  interactive?: boolean;
  accent?: RythuBotRoleVariant;
  onClick?: () => void;
}

/** Accessible bridge rendering the original RythuBot agricultural robot mascot. */
export const VoiceOrb: React.FC<VoiceOrbProps> = ({
  stage,
  audioLevel = 0,
  size = 'lg',
  interactive = false,
  accent = 'farmer',
  onClick,
}) => (
  <button
    type="button"
    onClick={onClick}
    disabled={!interactive}
    aria-label={STAGE_LABELS[stage].en}
    className={`inline-flex items-center justify-center rounded-full focus-visible:outline-[#69C9E8] ${
      interactive ? 'cursor-pointer transition-transform hover:scale-105 active:scale-95' : 'cursor-default'
    }`}
  >
    <RythuBotCharacter state={stageToState(stage)} variant={accent} audioLevel={audioLevel} size={size} />
  </button>
);

export const AudioWaveformBars: React.FC<{
  level: number;
  active: boolean;
  barCount?: number;
  dark?: boolean;
}> = ({ level, active, barCount = 22 }) => (
  <div className="flex h-10 items-center justify-center gap-1.5" aria-hidden="true">
    {Array.from({ length: barCount }).map((_, i) => {
      const centerDist = Math.abs(i - (barCount - 1) / 2) / ((barCount - 1) / 2);
      const shaped = Math.max(0, 1 - centerDist * 0.72);
      const heightPx = active ? Math.max(6, Math.round(6 + level * 32 * shaped * (0.68 + ((i * 13) % 5) * 0.1))) : 6;
      const barColor =
        active && level > 0.02
          ? i % 3 === 0
            ? 'bg-[#F4C95D]'
            : i % 2 === 0
            ? 'bg-[#69C9E8]'
            : 'bg-[#76B947]'
          : 'bg-[#D4E3C3]';
      return (
        <span
          key={i}
          className={`w-1.5 rounded-full transition-[height] duration-75 ${barColor}`}
          style={{ height: `${heightPx}px` }}
        />
      );
    })}
  </div>
);
