import React from 'react';
import {
  RythuBotCharacter,
  RythuBotRoleVariant,
  RythuBotSize,
  RythuBotVoiceState,
} from './RythuBot';

export type RythuMood = RythuBotVoiceState;
export type RythuRoleVariant = RythuBotRoleVariant;

interface RythuMascotProps {
  mood?: RythuMood;
  variant?: RythuRoleVariant;
  audioLevel?: number;
  size?: RythuBotSize;
  badgeCount?: number;
  className?: string;
}

/** Backwards-compatible wrapper rendering the original RythuBot agricultural robot mascot. */
export const RythuMascot: React.FC<RythuMascotProps> = ({
  mood = 'idle',
  variant = 'farmer',
  audioLevel = 0,
  size = 'lg',
  badgeCount,
  className = '',
}) => (
  <RythuBotCharacter
    state={mood}
    variant={variant}
    audioLevel={audioLevel}
    size={size}
    badgeCount={badgeCount}
    className={className}
  />
);
