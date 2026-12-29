import React from 'react';

export type AgriculturalIllustrationName =
  | 'hero_marketplace'
  | 'farmer_field'
  | 'paddy_field'
  | 'red_chilli'
  | 'cotton'
  | 'maize'
  | 'tomato'
  | 'mango'
  | 'warehouse'
  | 'fpo_group'
  | 'buyer_trader'
  | 'tractor'
  | 'produce_basket'
  | 'transport_truck'
  | 'weighing_scale'
  | 'negotiation'
  | 'verified_document'
  | 'gst_document';

interface Props {
  name: AgriculturalIllustrationName;
  className?: string;
  label?: string;
}

/**
 * Cohesive original Indian agricultural vector illustration library matching RythuBot.
 * Palette: Crop Green #76B947, Leaf Green #367C39, Harvest Yellow #F4C95D,
 * Warm Cream #FFF9EC, Sky Blue #69C9E8, Terracotta #E88B59, Natural Ink #283B2A.
 */
export const AgriculturalIllustration: React.FC<Props> = ({ name, className = 'h-20 w-20', label }) => {
  const title = label || name.replace(/_/g, ' ');
  return (
    <svg
      viewBox="0 0 120 96"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={`shrink-0 ${className}`}
      role="img"
      aria-label={title}
    >
      {name === 'hero_marketplace' && (
        <g>
          {/* Soft warm sky + sun */}
          <rect x="4" y="6" width="112" height="84" rx="18" fill="#FFF9EC" stroke="#D4E3C3" strokeWidth="3" />
          <circle cx="92" cy="24" r="10" fill="#F4C95D" />
          {/* Rolling green Indian farm fields */}
          <path d="M4 62c22-14 48-10 70-2s30 4 42-4v20c0 8-6 14-14 14H18c-8 0-14-6-14-14V62Z" fill="#E8F2DC" />
          <path d="M4 69c24-10 52-4 76 3s26 2 36-3v7c0 8-6 14-14 14H18c-8 0-14-6-14-14v-7Z" fill="#76B947" />
          <path d="M16 84c20-6 42-4 62 2" stroke="#367C39" strokeWidth="2.5" strokeLinecap="round" opacity="0.5" />
          {/* Warehouse silhouette */}
          <rect x="14" y="34" width="26" height="24" rx="3" fill="#FFFFFF" stroke="#367C39" strokeWidth="2.5" />
          <path d="M10 36l17-12 17 12H10Z" fill="#E88B59" stroke="#283B2A" strokeWidth="2" strokeLinejoin="round" />
          <rect x="22" y="44" width="10" height="14" rx="2" fill="#F4C95D" />
          {/* Small connection arcs */}
          <path d="M42 36c14-12 30-12 42-2" stroke="#69C9E8" strokeWidth="2.5" strokeDasharray="4 4" strokeLinecap="round" />
          {/* Farmer basket & red chillies */}
          <path d="M52 58h24l-3 14H55l-3-14Z" fill="#E88B59" stroke="#283B2A" strokeWidth="2.2" strokeLinejoin="round" />
          <ellipse cx="60" cy="56" rx="6" ry="3.5" fill="#D9534F" />
          <ellipse cx="68" cy="56" rx="6" ry="3.5" fill="#D9534F" />
          {/* Mandi transport truck */}
          <rect x="82" y="46" width="24" height="16" rx="3" fill="#69C9E8" stroke="#283B2A" strokeWidth="2.2" />
          <rect x="74" y="52" width="10" height="10" rx="2" fill="#F4C95D" stroke="#283B2A" strokeWidth="2" />
          <circle cx="80" cy="64" r="4" fill="#283B2A" />
          <circle cx="99" cy="64" r="4" fill="#283B2A" />
        </g>
      )}

      {name === 'farmer_field' && (
        <g>
          <circle cx="60" cy="48" r="42" fill="#E8F2DC" />
          <circle cx="86" cy="26" r="8" fill="#F4C95D" />
          <path d="M18 66c16-10 34-8 50-2 12 4 22 4 34-2-4 18-22 28-42 28S22 80 18 66Z" fill="#76B947" />
          {/* Indian farmer figure */}
          <path d="M48 68c0-10 6-16 12-16s12 6 12 16" fill="#FFFFFF" stroke="#367C39" strokeWidth="3" strokeLinecap="round" />
          <circle cx="60" cy="42" r="9" fill="#E88B59" stroke="#283B2A" strokeWidth="2.5" />
          <path d="M42 38c6-12 30-12 36 0H42Z" fill="#F4C95D" stroke="#283B2A" strokeWidth="2.5" strokeLinejoin="round" />
          <rect x="40" y="37" width="40" height="4" rx="2" fill="#D1A232" />
          {/* Paddy stalk in hand */}
          <path d="M77 68V42" stroke="#367C39" strokeWidth="2.8" strokeLinecap="round" />
          <ellipse cx="74" cy="46" rx="4" ry="2.2" fill="#F4C95D" transform="rotate(-25 74 46)" />
          <ellipse cx="81" cy="50" rx="4" ry="2.2" fill="#F4C95D" transform="rotate(25 81 50)" />
        </g>
      )}

      {name === 'paddy_field' && (
        <g>
          <rect x="8" y="8" width="104" height="80" rx="18" fill="#FFF6DC" />
          <path d="M8 62c22-12 48-8 70 0 12 4 24 4 34-2v12c0 9-7 16-16 16H24c-9 0-16-7-16-16V62Z" fill="#76B947" />
          {[32, 52, 72, 90].map((x) => (
            <g key={x}>
              <path d={`M${x} 68c-2-18 2-32 6-42`} stroke="#367C39" strokeWidth="3" strokeLinecap="round" />
              <ellipse cx={x - 3} cy={38} rx="5" ry="2.5" fill="#F4C95D" transform={`rotate(-35 ${x - 3} 38)`} />
              <ellipse cx={x + 6} cy={33} rx="5" ry="2.5" fill="#F4C95D" transform={`rotate(25 ${x + 6} 33)`} />
              <ellipse cx={x + 2} cy={46} rx="5" ry="2.5" fill="#E88B59" transform={`rotate(20 ${x + 2} 46)`} />
            </g>
          ))}
        </g>
      )}

      {name === 'red_chilli' && (
        <g>
          <rect x="8" y="8" width="104" height="80" rx="18" fill="#FDEEE5" />
          {/* Red chilli curved pods */}
          <path d="M36 62c4-22 20-34 38-34-4 14-8 26-26 36-5 3-13 2-12-2Z" fill="#D9534F" stroke="#8C2623" strokeWidth="2.5" strokeLinejoin="round" />
          <path d="M74 28c4-5 10-7 14-4" stroke="#367C39" strokeWidth="3.2" strokeLinecap="round" />
          <path d="M52 68c6-16 20-26 36-26-4 12-10 22-26 28-5 2-11 1-10-2Z" fill="#E35F4A" stroke="#8C2623" strokeWidth="2.5" strokeLinejoin="round" />
          <path d="M88 42c4-4 9-5 12-2" stroke="#367C39" strokeWidth="3" strokeLinecap="round" />
          <ellipse cx="52" cy="48" rx="4" ry="1.8" fill="#FFFFFF" opacity="0.4" transform="rotate(-38 52 48)" />
        </g>
      )}

      {name === 'cotton' && (
        <g>
          <rect x="8" y="8" width="104" height="80" rx="18" fill="#E6F6FC" />
          <path d="M60 80V52" stroke="#367C39" strokeWidth="4" strokeLinecap="round" />
          <path d="M40 58c8-10 18-8 20-2 2-6 12-8 20 2-6 8-14 10-20 4-6 6-14 4-20-4Z" fill="#76B947" stroke="#367C39" strokeWidth="2" />
          <circle cx="48" cy="40" r="13" fill="#FFFFFF" stroke="#D4E3C3" strokeWidth="2.5" />
          <circle cx="72" cy="40" r="13" fill="#FFFFFF" stroke="#D4E3C3" strokeWidth="2.5" />
          <circle cx="60" cy="30" r="15" fill="#FFFFFF" stroke="#D4E3C3" strokeWidth="2.5" />
          <circle cx="60" cy="44" r="11" fill="#FFFFFF" />
        </g>
      )}

      {name === 'maize' && (
        <g>
          <rect x="8" y="8" width="104" height="80" rx="18" fill="#FFF6DC" />
          <ellipse cx="60" cy="44" rx="15" ry="28" fill="#F4C95D" stroke="#C49A2C" strokeWidth="2.8" />
          <path d="M49 34h22M47 44h26M49 54h22" stroke="#D1A232" strokeWidth="2.5" strokeLinecap="round" />
          <path d="M54 20v46M66 20v46" stroke="#D1A232" strokeWidth="2" strokeLinecap="round" opacity="0.6" />
          <path d="M60 72c-16-4-24-18-22-36 12 8 18 20 22 36Z" fill="#76B947" stroke="#367C39" strokeWidth="2.5" />
          <path d="M60 72c16-4 24-18 22-36-12 8-18 20-22 36Z" fill="#5A9532" stroke="#367C39" strokeWidth="2.5" />
        </g>
      )}

      {name === 'tomato' && (
        <g>
          <rect x="8" y="8" width="104" height="80" rx="18" fill="#FDEEE5" />
          <circle cx="48" cy="54" r="21" fill="#D9534F" stroke="#8C2623" strokeWidth="2.5" />
          <circle cx="74" cy="48" r="22" fill="#E35F4A" stroke="#8C2623" strokeWidth="2.5" />
          <path d="M74 26c-4 2-6 6-8 7m8-7c4 2 6 6 8 7m-8-7v-6" stroke="#367C39" strokeWidth="3.5" strokeLinecap="round" />
          <ellipse cx="66" cy="40" rx="4" ry="2.5" fill="#FFFFFF" opacity="0.4" transform="rotate(-25 66 40)" />
        </g>
      )}

      {name === 'mango' && (
        <g>
          <rect x="8" y="8" width="104" height="80" rx="18" fill="#FFF6DC" />
          <path d="M60 22v-8" stroke="#367C39" strokeWidth="3.5" strokeLinecap="round" />
          <path d="M60 19c14-8 26-6 30 4-10 8-22 6-30-4Z" fill="#76B947" stroke="#367C39" strokeWidth="2.2" />
          <path d="M62 22c-24 2-32 28-18 48 10 14 28 12 36-4 10-20 4-44-18-44Z" fill="#F4C95D" stroke="#C46838" strokeWidth="2.6" />
          <path d="M52 38c-2 8-1 16 3 22" stroke="#FFFFFF" strokeWidth="3.5" strokeLinecap="round" opacity="0.5" />
        </g>
      )}

      {name === 'warehouse' && (
        <g>
          <rect x="8" y="8" width="104" height="80" rx="18" fill="#E8F2DC" />
          <rect x="20" y="38" width="80" height="42" rx="4" fill="#FFFFFF" stroke="#367C39" strokeWidth="3" />
          <path d="M12 40L60 14l48 26H12Z" fill="#E88B59" stroke="#283B2A" strokeWidth="3" strokeLinejoin="round" />
          <rect x="44" y="52" width="32" height="28" rx="3" fill="#F4C95D" stroke="#283B2A" strokeWidth="2.5" />
          <path d="M44 62h32M44 71h32" stroke="#C49A2C" strokeWidth="2" />
          <rect x="26" y="48" width="12" height="12" rx="2" fill="#69C9E8" />
          <rect x="82" y="48" width="12" height="12" rx="2" fill="#69C9E8" />
        </g>
      )}

      {name === 'fpo_group' && (
        <g>
          <circle cx="60" cy="48" r="42" fill="#FDEEE5" />
          {/* Three farmers standing together under golden harvest sun */}
          <path d="M18 70c2-14 14-20 20-20s18 6 20 20" fill="#76B947" stroke="#367C39" strokeWidth="2.5" />
          <circle cx="38" cy="40" r="8" fill="#E88B59" stroke="#283B2A" strokeWidth="2.2" />
          <path d="M62 70c2-14 14-20 20-20s18 6 20 20" fill="#69C9E8" stroke="#3FA3C6" strokeWidth="2.5" />
          <circle cx="82" cy="40" r="8" fill="#E88B59" stroke="#283B2A" strokeWidth="2.2" />
          {/* Center leader */}
          <path d="M38 76c2-18 14-24 22-24s20 6 22 24" fill="#FFFFFF" stroke="#367C39" strokeWidth="3" />
          <circle cx="60" cy="38" r="9.5" fill="#E88B59" stroke="#283B2A" strokeWidth="2.5" />
          <path d="M44 33c5-10 27-10 32 0H44Z" fill="#F4C95D" stroke="#283B2A" strokeWidth="2.4" strokeLinejoin="round" />
        </g>
      )}

      {name === 'buyer_trader' && (
        <g>
          <circle cx="60" cy="48" r="42" fill="#E6F6FC" />
          {/* Produce basket */}
          <path d="M22 58h24l-3 18H25l-3-18Z" fill="#F4C95D" stroke="#283B2A" strokeWidth="2.4" strokeLinejoin="round" />
          <circle cx="30" cy="54" r="5" fill="#D9534F" />
          <circle cx="38" cy="54" r="5" fill="#76B947" />
          {/* Buyer trader figure with clipboard */}
          <path d="M48 76c2-18 14-24 24-24s22 6 24 24" fill="#69C9E8" stroke="#3FA3C6" strokeWidth="3" />
          <circle cx="72" cy="38" r="10" fill="#E88B59" stroke="#283B2A" strokeWidth="2.5" />
          <path d="M62 35c2-8 18-8 20 0" fill="#283B2A" />
          <rect x="78" y="54" width="18" height="22" rx="3" fill="#FFFFFF" stroke="#283B2A" strokeWidth="2.2" />
          <path d="M82 61h10M82 67h7" stroke="#367C39" strokeWidth="2" strokeLinecap="round" />
        </g>
      )}

      {name === 'tractor' && (
        <g>
          <rect x="8" y="8" width="104" height="80" rx="18" fill="#E8F2DC" />
          <rect x="16" y="68" width="88" height="6" rx="3" fill="#D1A232" />
          <rect x="34" y="34" width="24" height="24" rx="4" fill="#76B947" stroke="#367C39" strokeWidth="3" />
          <rect x="56" y="42" width="32" height="16" rx="4" fill="#367C39" />
          <rect x="40" y="38" width="12" height="10" rx="2" fill="#E6F6FC" />
          <path d="M80 42V28" stroke="#283B2A" strokeWidth="4" strokeLinecap="round" />
          <circle cx="42" cy="62" r="13" fill="#283B2A" />
          <circle cx="42" cy="62" r="5" fill="#F4C95D" />
          <circle cx="80" cy="65" r="9" fill="#283B2A" />
          <circle cx="80" cy="65" r="3.5" fill="#F4C95D" />
        </g>
      )}

      {name === 'produce_basket' && (
        <g>
          <rect x="8" y="8" width="104" height="80" rx="18" fill="#FFF9EC" stroke="#D4E3C3" strokeWidth="2.5" />
          <circle cx="44" cy="40" r="10" fill="#D9534F" />
          <circle cx="60" cy="36" r="11" fill="#F4C95D" />
          <circle cx="76" cy="40" r="10" fill="#76B947" />
          <path d="M26 44h68l-8 32H34l-8-32Z" fill="#E88B59" stroke="#283B2A" strokeWidth="2.8" strokeLinejoin="round" />
          <path d="M36 54h48M40 64h40" stroke="#C46838" strokeWidth="2.5" strokeLinecap="round" />
        </g>
      )}

      {name === 'transport_truck' && (
        <g>
          <rect x="8" y="8" width="104" height="80" rx="18" fill="#E6F6FC" />
          <rect x="18" y="34" width="52" height="30" rx="4" fill="#F4C95D" stroke="#283B2A" strokeWidth="2.8" />
          <path d="M70 40h20l10 14v10H70V40Z" fill="#69C9E8" stroke="#283B2A" strokeWidth="2.8" strokeLinejoin="round" />
          <path d="M75 44h11l5 8H75v-8Z" fill="#FFFFFF" />
          <circle cx="34" cy="66" r="9" fill="#283B2A" />
          <circle cx="34" cy="66" r="3.5" fill="#E8F2DC" />
          <circle cx="84" cy="66" r="9" fill="#283B2A" />
          <circle cx="84" cy="66" r="3.5" fill="#E8F2DC" />
        </g>
      )}

      {name === 'weighing_scale' && (
        <g>
          <rect x="8" y="8" width="104" height="80" rx="18" fill="#FFF6DC" />
          {/* Produce sack */}
          <path d="M40 54c0-18 8-28 20-28s20 10 20 28H40Z" fill="#E88B59" stroke="#283B2A" strokeWidth="2.6" />
          <rect x="52" y="22" width="16" height="6" rx="3" fill="#C46838" />
          {/* Weighing platform */}
          <rect x="24" y="54" width="72" height="10" rx="3" fill="#76B947" stroke="#367C39" strokeWidth="2.6" />
          {/* Display column */}
          <rect x="34" y="64" width="52" height="16" rx="4" fill="#15251F" />
          <text x="60" y="76" textAnchor="middle" fontSize="11" fontWeight="800" fill="#69C9E8">₹ / KG</text>
        </g>
      )}

      {name === 'negotiation' && (
        <g>
          <rect x="8" y="8" width="104" height="80" rx="18" fill="#E8F2DC" />
          {/* Left green speech bubble */}
          <rect x="16" y="22" width="44" height="28" rx="12" fill="#76B947" stroke="#367C39" strokeWidth="2.5" />
          <text x="38" y="41" textAnchor="middle" fontSize="13" fontWeight="800" fill="#FFFFFF">₹165</text>
          {/* Right blue speech bubble */}
          <rect x="60" y="42" width="44" height="28" rx="12" fill="#69C9E8" stroke="#3FA3C6" strokeWidth="2.5" />
          <text x="82" y="61" textAnchor="middle" fontSize="13" fontWeight="800" fill="#15251F">₹170</text>
          {/* Handshake check */}
          <circle cx="60" cy="48" r="10" fill="#F4C95D" stroke="#283B2A" strokeWidth="2.5" />
          <path d="M55.5 48l3 3 6-6" stroke="#283B2A" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" />
        </g>
      )}

      {name === 'verified_document' && (
        <g>
          <rect x="8" y="8" width="104" height="80" rx="18" fill="#E8F2DC" />
          <rect x="30" y="16" width="52" height="64" rx="8" fill="#FFFFFF" stroke="#367C39" strokeWidth="3" />
          <path d="M40 32h32M40 42h24M40 52h18" stroke="#93A68D" strokeWidth="3.5" strokeLinecap="round" />
          <circle cx="78" cy="64" r="16" fill="#76B947" stroke="#367C39" strokeWidth="3" />
          <path d="M71 64l5 5 9-10" stroke="#FFFFFF" strokeWidth="3.5" strokeLinecap="round" strokeLinejoin="round" />
        </g>
      )}

      {name === 'gst_document' && (
        <g>
          <rect x="8" y="8" width="104" height="80" rx="18" fill="#E6F6FC" />
          <rect x="30" y="16" width="52" height="64" rx="8" fill="#FFFFFF" stroke="#3FA3C6" strokeWidth="3" />
          <text x="56" y="36" textAnchor="middle" fontSize="12" fontWeight="800" fill="#283B2A">GST</text>
          <path d="M40 46h32M40 56h22" stroke="#69C9E8" strokeWidth="3.5" strokeLinecap="round" />
          <circle cx="78" cy="64" r="16" fill="#69C9E8" stroke="#3FA3C6" strokeWidth="3" />
          <path d="M71 64l5 5 9-10" stroke="#15251F" strokeWidth="3.5" strokeLinecap="round" strokeLinejoin="round" />
        </g>
      )}
    </svg>
  );
};
