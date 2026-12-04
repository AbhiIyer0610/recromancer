// Halloween art kit: inline SVG only, no images, no hosts, no ids, no gradients.
// Every component is decorative (aria-hidden). Colours are literal hex, so they are not part of the contrast tokens.

export interface ArtProps {
  className?: string;
}

export function Ghost({ className = "" }: ArtProps) {
  return (
    <svg className={`art ${className}`} viewBox="0 0 100 124" aria-hidden="true" focusable="false">
      <path className="g-body" d="M14 50 C14 24 30 6 50 6 C70 6 86 24 86 50 L86 104 Q77 120 68 104 Q59 120 50 104 Q41 120 32 104 Q23 120 14 104 Z" fill="#f4efff"/><path d="M70 14 C82 22 86 36 86 52 L86 104 Q82 112 78 110 C80 80 78 40 62 12 Z" fill="#d9d0f2" opacity="0.75"/><ellipse className="g-arm-l" cx="12" cy="72" rx="10" ry="6" transform="rotate(28 12 72)" fill="#f4efff"/><ellipse className="g-arm-r" cx="88" cy="72" rx="10" ry="6" transform="rotate(-28 88 72)" fill="#f4efff"/><ellipse cx="37" cy="46" rx="6.5" ry="9" fill="#1b1233"/><ellipse cx="63" cy="46" rx="6.5" ry="9" fill="#1b1233"/><circle cx="65" cy="42" r="2" fill="#ffffff"/><circle cx="39" cy="42" r="2" fill="#ffffff"/><ellipse cx="27" cy="62" rx="6" ry="3.6" fill="#ff9ec7" opacity="0.65"/><ellipse cx="73" cy="62" rx="6" ry="3.6" fill="#ff9ec7" opacity="0.65"/><ellipse cx="50" cy="68" rx="6" ry="8" fill="#1b1233"/>
    </svg>
  );
}

export function GhostBoo({ className = "" }: ArtProps) {
  return (
    <svg className={`art ${className}`} viewBox="0 0 100 124" aria-hidden="true" focusable="false">
      <path className="g-body" d="M14 50 C14 24 30 6 50 6 C70 6 86 24 86 50 L86 104 Q77 120 68 104 Q59 120 50 104 Q41 120 32 104 Q23 120 14 104 Z" fill="#f4efff"/><path d="M70 14 C82 22 86 36 86 52 L86 104 Q82 112 78 110 C80 80 78 40 62 12 Z" fill="#d9d0f2" opacity="0.75"/><path className="g-arm-l" d="M16 66 C2 56 0 40 6 28 C10 24 16 28 14 34 C12 42 18 50 24 56 Z" fill="#f4efff"/><path className="g-arm-r" d="M84 66 C98 56 100 40 94 28 C90 24 84 28 86 34 C88 42 82 50 76 56 Z" fill="#f4efff"/><ellipse cx="37" cy="46" rx="6.5" ry="9" fill="#1b1233"/><ellipse cx="63" cy="46" rx="6.5" ry="9" fill="#1b1233"/><circle cx="65" cy="42" r="2" fill="#ffffff"/><circle cx="39" cy="42" r="2" fill="#ffffff"/><ellipse cx="27" cy="62" rx="6" ry="3.6" fill="#ff9ec7" opacity="0.65"/><ellipse cx="73" cy="62" rx="6" ry="3.6" fill="#ff9ec7" opacity="0.65"/><ellipse cx="50" cy="72" rx="9" ry="12" fill="#1b1233"/><ellipse cx="50" cy="77" rx="5" ry="5" fill="#ff7a8a"/>
    </svg>
  );
}

export function GhostWink({ className = "" }: ArtProps) {
  return (
    <svg className={`art ${className}`} viewBox="0 0 100 124" aria-hidden="true" focusable="false">
      <path className="g-body" d="M14 50 C14 24 30 6 50 6 C70 6 86 24 86 50 L86 104 Q77 120 68 104 Q59 120 50 104 Q41 120 32 104 Q23 120 14 104 Z" fill="#f4efff"/><path d="M70 14 C82 22 86 36 86 52 L86 104 Q82 112 78 110 C80 80 78 40 62 12 Z" fill="#d9d0f2" opacity="0.75"/><ellipse className="g-arm-l" cx="12" cy="72" rx="10" ry="6" transform="rotate(28 12 72)" fill="#f4efff"/><ellipse className="g-arm-r" cx="88" cy="72" rx="10" ry="6" transform="rotate(-28 88 72)" fill="#f4efff"/><ellipse cx="37" cy="46" rx="6.5" ry="9" fill="#1b1233"/><path d="M56 48 Q63 40 70 48" fill="none" stroke="#1b1233" strokeWidth="3.5" strokeLinecap="round"/><circle cx="39" cy="42" r="2" fill="#ffffff"/><ellipse cx="27" cy="62" rx="6" ry="3.6" fill="#ff9ec7" opacity="0.65"/><ellipse cx="73" cy="62" rx="6" ry="3.6" fill="#ff9ec7" opacity="0.65"/><path d="M40 66 Q50 78 60 66" fill="none" stroke="#1b1233" strokeWidth="3.5" strokeLinecap="round"/><ellipse cx="52" cy="74" rx="4" ry="3" fill="#ff7a8a"/>
    </svg>
  );
}

export function Pumpkin({ className = "" }: ArtProps) {
  return (
    <svg className={`art ${className}`} viewBox="0 0 120 112" aria-hidden="true" focusable="false">
      <ellipse cx="60" cy="62" rx="55" ry="46" fill="#ff8a1f" opacity="0.18"/><ellipse cx="34" cy="64" rx="27" ry="38" fill="#e8640a"/><ellipse cx="86" cy="64" rx="27" ry="38" fill="#e8640a"/><ellipse cx="46" cy="64" rx="26" ry="40" fill="#ff8a1f"/><ellipse cx="74" cy="64" rx="26" ry="40" fill="#ff8a1f"/><ellipse cx="60" cy="64" rx="22" ry="42" fill="#ff9a2e"/><path d="M60 24 C58 14 62 8 68 4 C70 10 68 18 66 24 Z" fill="#3b6b2c"/><path d="M60 24 C50 22 42 24 38 30" fill="none" stroke="#2f5a22" strokeWidth="3" strokeLinecap="round"/><g className="p-face"><path d="M38 52 L50 52 L44 40 Z" fill="#ffe27a"/><path d="M70 52 L82 52 L76 40 Z" fill="#ffe27a"/><path d="M60 60 L65 68 L55 68 Z" fill="#ffe27a"/><path d="M34 74 L42 82 L48 74 L54 84 L60 76 L66 84 L72 74 L78 82 L86 74 L84 90 Q60 104 36 90 Z" fill="#ffe27a"/></g>
    </svg>
  );
}

export function Bat({ className = "" }: ArtProps) {
  return (
    <svg className={`art ${className}`} viewBox="0 0 120 60" aria-hidden="true" focusable="false">
      <g className="wing-l"><path d="M60 30 C46 14 22 12 4 24 C14 26 18 32 18 38 C24 34 30 36 32 44 C38 38 46 40 50 48 C54 42 58 40 60 40 Z" fill="#1a1230" stroke="#6a4cc2" strokeWidth="1.2"/></g><g className="wing-r"><path d="M60 30 C74 14 98 12 116 24 C106 26 102 32 102 38 C96 34 90 36 88 44 C82 38 74 40 70 48 C66 42 62 40 60 40 Z" fill="#1a1230" stroke="#6a4cc2" strokeWidth="1.2"/></g><ellipse cx="60" cy="38" rx="8" ry="12" fill="#1a1230" stroke="#6a4cc2" strokeWidth="1.2"/><path d="M54 28 L52 18 L58 25 Z M66 28 L68 18 L62 25 Z" fill="#1a1230" stroke="#6a4cc2" strokeWidth="1"/><circle cx="57" cy="34" r="1.8" fill="#ff5a6a"/><circle cx="63" cy="34" r="1.8" fill="#ff5a6a"/>
    </svg>
  );
}

export function Spider({ className = "" }: ArtProps) {
  return (
    <svg className={`art ${className}`} viewBox="0 0 60 92" aria-hidden="true" focusable="false">
      <line className="s-thread" x1="30" y1="0" x2="30" y2="44" stroke="#cfc6ee" strokeWidth="1.4" opacity="0.7"/><polyline points="24,48 12,38 4,50" fill="none" stroke="#1b1233" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round"/><polyline points="24,52 8,48 2,64" fill="none" stroke="#1b1233" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round"/><polyline points="24,55 10,58 6,76" fill="none" stroke="#1b1233" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round"/><polyline points="24,58 16,66 16,84" fill="none" stroke="#1b1233" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round"/><polyline points="36,48 48,38 56,50" fill="none" stroke="#1b1233" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round"/><polyline points="36,52 52,48 58,64" fill="none" stroke="#1b1233" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round"/><polyline points="36,55 50,58 54,76" fill="none" stroke="#1b1233" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round"/><polyline points="36,58 44,66 44,84" fill="none" stroke="#1b1233" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round"/><ellipse cx="30" cy="58" rx="11" ry="13" fill="#1b1233" stroke="#6a4cc2" strokeWidth="1"/><circle cx="30" cy="44" r="7" fill="#1b1233" stroke="#6a4cc2" strokeWidth="1"/><circle cx="27.5" cy="43" r="2" fill="#ffffff"/><circle cx="32.5" cy="43" r="2" fill="#ffffff"/><circle cx="27.5" cy="43" r="0.9" fill="#1b1233"/><circle cx="32.5" cy="43" r="0.9" fill="#1b1233"/><path d="M26 54 L30 62 L34 54 Z" fill="#ff7a18" opacity="0.8"/>
    </svg>
  );
}

export function Tombstone({ className = "" }: ArtProps) {
  return (
    <svg className={`art ${className}`} viewBox="0 0 70 94" aria-hidden="true" focusable="false">
      <path d="M6 88 V36 C6 14 20 4 35 4 C50 4 64 14 64 36 V88 Z" fill="#6f6a96"/><path d="M12 88 V37 C12 19 23 10 35 10 C47 10 58 19 58 37 V88 Z" fill="#59547e"/><text x="35" y="40" textAnchor="middle" fontFamily="Georgia, serif" fontWeight="700" fontSize="15" fill="#2a2645">RIP</text><path d="M24 50 L46 50 M28 58 L42 58" stroke="#3b3760" strokeWidth="2.4" strokeLinecap="round"/><path d="M40 14 L36 26 L42 32 L37 44" fill="none" stroke="#3b3760" strokeWidth="1.4" strokeLinecap="round" opacity="0.8"/><path d="M0 90 Q6 78 10 90 Q16 76 20 90 Q26 80 30 90 Q38 74 42 90 Q50 78 54 90 Q62 80 70 90 Z" fill="#1d3a2c"/>
    </svg>
  );
}

export function Candle({ className = "" }: ArtProps) {
  return (
    <svg className={`art ${className}`} viewBox="0 0 40 94" aria-hidden="true" focusable="false">
      <g className="flame"><path d="M20 8 C28 20 30 28 20 36 C10 28 12 20 20 8 Z" fill="#ffb347"/><path d="M20 20 C24 26 24 30 20 34 C16 30 16 26 20 20 Z" fill="#fff2a8"/></g><line x1="20" y1="36" x2="20" y2="42" stroke="#3a2a22" strokeWidth="2" strokeLinecap="round"/><rect x="10" y="42" width="20" height="44" rx="4" fill="#f3e6c4"/><path d="M10 52 Q10 62 14 62 Q16 62 16 54 Z" fill="#fff6dc"/><rect x="22" y="42" width="8" height="44" rx="3" fill="#dccb9e" opacity="0.7"/><ellipse cx="20" cy="88" rx="17" ry="5" fill="#5a4a72"/>
    </svg>
  );
}

export function Cobweb({ className = "" }: ArtProps) {
  return (
    <svg className={`art ${className}`} viewBox="0 0 140 140" aria-hidden="true" focusable="false">
      <g fill="none" stroke="#d9d0f2" strokeWidth="1.3" strokeLinecap="round" opacity="0.5"><line x1="0" y1="0" x2="140" y2="0"/><line x1="0" y1="0" x2="133.1" y2="43.3"/><line x1="0" y1="0" x2="113.3" y2="82.3"/><line x1="0" y1="0" x2="82.3" y2="113.3"/><line x1="0" y1="0" x2="43.3" y2="133.1"/><line x1="0" y1="0" x2="0" y2="140"/><path d="M35 0 Q28 4.4 33.3 10.8 Q25.3 12.9 28.3 20.6 Q20 20 20.6 28.3 Q12.9 25.3 10.8 33.3 Q4.4 28 0 35"/><path d="M63 0 Q50.4 8 59.9 19.5 Q45.5 23.2 51 37 Q36.1 36.1 37 51 Q23.2 45.5 19.5 59.9 Q8 50.4 0 63"/><path d="M91 0 Q72.8 11.5 86.5 28.1 Q65.7 33.5 73.6 53.5 Q52.1 52.1 53.5 73.6 Q33.5 65.7 28.1 86.5 Q11.5 72.8 0 91"/><path d="M119 0 Q95.2 15.1 113.2 36.8 Q85.9 43.8 96.3 69.9 Q68.1 68.1 69.9 96.3 Q43.8 85.9 36.8 113.2 Q15.1 95.2 0 119"/></g>
    </svg>
  );
}

export function Moon({ className = "" }: ArtProps) {
  return (
    <svg className={`art ${className}`} viewBox="0 0 120 120" aria-hidden="true" focusable="false">
      <circle cx="60" cy="60" r="50" fill="#fff4c2"/><circle cx="60" cy="60" r="50" fill="#f3e39a" opacity="0.35"/><circle cx="42" cy="44" r="9" fill="#e5d489" opacity="0.8"/><circle cx="78" cy="70" r="12" fill="#e5d489" opacity="0.75"/><circle cx="50" cy="82" r="6" fill="#e5d489" opacity="0.7"/><circle cx="82" cy="40" r="5" fill="#e5d489" opacity="0.7"/>
    </svg>
  );
}

export function DeadTree({ className = "" }: ArtProps) {
  return (
    <svg className={`art ${className}`} viewBox="0 0 160 236" aria-hidden="true" focusable="false">
      <path d="M82 230 C80 190 86 160 78 120 C76 100 80 84 82 70" fill="none" stroke="#150f26" strokeLinecap="round" strokeWidth="18"/><path d="M80 150 C60 136 44 120 30 96" fill="none" stroke="#150f26" strokeLinecap="round" strokeWidth="9"/><path d="M30 96 C24 86 20 76 22 62" fill="none" stroke="#150f26" strokeLinecap="round" strokeWidth="5"/><path d="M30 96 C20 94 12 98 6 108" fill="none" stroke="#150f26" strokeLinecap="round" strokeWidth="4"/><path d="M82 120 C104 106 120 90 128 66" fill="none" stroke="#150f26" strokeLinecap="round" strokeWidth="9"/><path d="M128 66 C136 58 142 52 146 40" fill="none" stroke="#150f26" strokeLinecap="round" strokeWidth="5"/><path d="M128 66 C140 68 150 74 156 84" fill="none" stroke="#150f26" strokeLinecap="round" strokeWidth="4"/><path d="M82 76 C70 60 62 46 60 30" fill="none" stroke="#150f26" strokeLinecap="round" strokeWidth="7"/><path d="M82 76 C94 62 100 48 98 32" fill="none" stroke="#150f26" strokeLinecap="round" strokeWidth="6"/><path d="M60 30 C56 22 56 16 60 8" fill="none" stroke="#150f26" strokeLinecap="round" strokeWidth="3.5"/><path d="M98 32 C102 24 104 16 102 8" fill="none" stroke="#150f26" strokeLinecap="round" strokeWidth="3.5"/><ellipse cx="82" cy="172" rx="6" ry="9" fill="#0a0716"/><g className="tree-eyes"><circle cx="79.5" cy="170" r="2" fill="#ffd54a"/><circle cx="85" cy="170" r="2" fill="#ffd54a"/></g>
    </svg>
  );
}

export function Cauldron({ className = "" }: ArtProps) {
  return (
    <svg className={`art ${className}`} viewBox="0 0 120 108" aria-hidden="true" focusable="false">
      <g className="bubbles"><circle className="b1" cx="46" cy="30" r="6" fill="#8ff0c4" opacity="0.85"/><circle className="b2" cx="62" cy="22" r="4.5" fill="#8ff0c4" opacity="0.8"/><circle className="b3" cx="76" cy="32" r="5.5" fill="#8ff0c4" opacity="0.85"/></g><path d="M18 46 C16 80 30 96 60 96 C90 96 104 80 102 46 Z" fill="#241a3a" stroke="#6a4cc2" strokeWidth="2"/><ellipse cx="60" cy="46" rx="42" ry="10" fill="#8ff0c4"/><ellipse cx="60" cy="46" rx="42" ry="10" fill="none" stroke="#6a4cc2" strokeWidth="3"/><ellipse cx="60" cy="48" rx="30" ry="5" fill="#5fd7a2" opacity="0.7"/><path d="M30 92 L24 104 M90 92 L96 104" stroke="#241a3a" strokeWidth="7" strokeLinecap="round"/><path d="M28 66 Q40 74 36 86" fill="none" stroke="#3a2c58" strokeWidth="3" strokeLinecap="round" opacity="0.8"/>
    </svg>
  );
}

export function Skull({ className = "" }: ArtProps) {
  return (
    <svg className={`art ${className}`} viewBox="0 0 100 90" aria-hidden="true" focusable="false">
      <path d="M10 40 C10 16 28 4 50 4 C72 4 90 16 90 40 C90 52 84 60 78 64 L78 78 Q78 84 72 84 L28 84 Q22 84 22 78 L22 64 C16 60 10 52 10 40 Z" fill="#f2ecd8"/><ellipse cx="34" cy="42" rx="11" ry="12" fill="#1b1233"/><ellipse cx="66" cy="42" rx="11" ry="12" fill="#1b1233"/><path d="M50 52 L44 64 L56 64 Z" fill="#1b1233"/><path d="M34 84 V72 M42 84 V72 M50 84 V72 M58 84 V72 M66 84 V72" stroke="#1b1233" strokeWidth="2.4"/><circle className="skull-eye" cx="34" cy="42" r="3.4" fill="#ff7a18"/><circle className="skull-eye" cx="66" cy="42" r="3.4" fill="#ff7a18"/>
    </svg>
  );
}

export function OuijaBoard({ className = "" }: ArtProps) {
  return (
    <svg className={`art ${className}`} viewBox="0 0 520 320" aria-hidden="true" focusable="false">
      <rect x="4" y="4" width="512" height="312" rx="34" fill="#2b1d12" stroke="#ff9a2e" strokeWidth="5"/><rect x="16" y="16" width="488" height="288" rx="26" fill="none" stroke="#ff9a2e" strokeWidth="1.6" opacity="0.7"/><path d="M24 60 Q130 54 260 64 T496 57" fill="none" stroke="#3a2818" strokeWidth="2" opacity="0.7"/><path d="M24 110 Q130 104 260 114 T496 107" fill="none" stroke="#3a2818" strokeWidth="2" opacity="0.7"/><path d="M24 160 Q130 154 260 164 T496 157" fill="none" stroke="#3a2818" strokeWidth="2" opacity="0.7"/><path d="M24 210 Q130 204 260 214 T496 207" fill="none" stroke="#3a2818" strokeWidth="2" opacity="0.7"/><path d="M24 260 Q130 254 260 264 T496 257" fill="none" stroke="#3a2818" strokeWidth="2" opacity="0.7"/><text x="35.3" y="227.4" textAnchor="middle" fontFamily="Georgia, serif" fontWeight="700" fontSize="22" fill="#f6dfb2" transform="rotate(-35.2 35.3 220.4)">A</text><text x="59.5" y="187.7" textAnchor="middle" fontFamily="Georgia, serif" fontWeight="700" fontSize="22" fill="#f6dfb2" transform="rotate(-29.3 59.5 180.7)">B</text><text x="90.6" y="153.2" textAnchor="middle" fontFamily="Georgia, serif" fontWeight="700" fontSize="22" fill="#f6dfb2" transform="rotate(-23.5 90.6 146.2)">C</text><text x="127.5" y="125" textAnchor="middle" fontFamily="Georgia, serif" fontWeight="700" fontSize="22" fill="#f6dfb2" transform="rotate(-17.6 127.5 118)">D</text><text x="169.1" y="104.1" textAnchor="middle" fontFamily="Georgia, serif" fontWeight="700" fontSize="22" fill="#f6dfb2" transform="rotate(-11.7 169.1 97.1)">E</text><text x="213.7" y="91.3" textAnchor="middle" fontFamily="Georgia, serif" fontWeight="700" fontSize="22" fill="#f6dfb2" transform="rotate(-5.9 213.7 84.3)">F</text><text x="260" y="87" textAnchor="middle" fontFamily="Georgia, serif" fontWeight="700" fontSize="22" fill="#f6dfb2" transform="rotate(-0 260 80)">G</text><text x="306.3" y="91.3" textAnchor="middle" fontFamily="Georgia, serif" fontWeight="700" fontSize="22" fill="#f6dfb2" transform="rotate(5.9 306.3 84.3)">H</text><text x="350.9" y="104.1" textAnchor="middle" fontFamily="Georgia, serif" fontWeight="700" fontSize="22" fill="#f6dfb2" transform="rotate(11.7 350.9 97.1)">I</text><text x="392.5" y="125" textAnchor="middle" fontFamily="Georgia, serif" fontWeight="700" fontSize="22" fill="#f6dfb2" transform="rotate(17.6 392.5 118)">J</text><text x="429.4" y="153.2" textAnchor="middle" fontFamily="Georgia, serif" fontWeight="700" fontSize="22" fill="#f6dfb2" transform="rotate(23.5 429.4 146.2)">K</text><text x="460.5" y="187.7" textAnchor="middle" fontFamily="Georgia, serif" fontWeight="700" fontSize="22" fill="#f6dfb2" transform="rotate(29.3 460.5 180.7)">L</text><text x="484.7" y="227.4" textAnchor="middle" fontFamily="Georgia, serif" fontWeight="700" fontSize="22" fill="#f6dfb2" transform="rotate(35.2 484.7 220.4)">M</text><text x="78.4" y="248.4" textAnchor="middle" fontFamily="Georgia, serif" fontWeight="700" fontSize="22" fill="#f6dfb2" transform="rotate(-35.2 78.4 241.4)">N</text><text x="98" y="216.4" textAnchor="middle" fontFamily="Georgia, serif" fontWeight="700" fontSize="22" fill="#f6dfb2" transform="rotate(-29.3 98 209.4)">O</text><text x="123.1" y="188.5" textAnchor="middle" fontFamily="Georgia, serif" fontWeight="700" fontSize="22" fill="#f6dfb2" transform="rotate(-23.5 123.1 181.5)">P</text><text x="153" y="165.7" textAnchor="middle" fontFamily="Georgia, serif" fontWeight="700" fontSize="22" fill="#f6dfb2" transform="rotate(-17.6 153 158.7)">Q</text><text x="186.5" y="148.8" textAnchor="middle" fontFamily="Georgia, serif" fontWeight="700" fontSize="22" fill="#f6dfb2" transform="rotate(-11.7 186.5 141.8)">R</text><text x="222.6" y="138.5" textAnchor="middle" fontFamily="Georgia, serif" fontWeight="700" fontSize="22" fill="#f6dfb2" transform="rotate(-5.9 222.6 131.5)">S</text><text x="260" y="135" textAnchor="middle" fontFamily="Georgia, serif" fontWeight="700" fontSize="22" fill="#f6dfb2" transform="rotate(-0 260 128)">T</text><text x="297.4" y="138.5" textAnchor="middle" fontFamily="Georgia, serif" fontWeight="700" fontSize="22" fill="#f6dfb2" transform="rotate(5.9 297.4 131.5)">U</text><text x="333.5" y="148.8" textAnchor="middle" fontFamily="Georgia, serif" fontWeight="700" fontSize="22" fill="#f6dfb2" transform="rotate(11.7 333.5 141.8)">V</text><text x="367" y="165.7" textAnchor="middle" fontFamily="Georgia, serif" fontWeight="700" fontSize="22" fill="#f6dfb2" transform="rotate(17.6 367 158.7)">W</text><text x="396.9" y="188.5" textAnchor="middle" fontFamily="Georgia, serif" fontWeight="700" fontSize="22" fill="#f6dfb2" transform="rotate(23.5 396.9 181.5)">X</text><text x="422" y="216.4" textAnchor="middle" fontFamily="Georgia, serif" fontWeight="700" fontSize="22" fill="#f6dfb2" transform="rotate(29.3 422 209.4)">Y</text><text x="441.6" y="248.4" textAnchor="middle" fontFamily="Georgia, serif" fontWeight="700" fontSize="22" fill="#f6dfb2" transform="rotate(35.2 441.6 241.4)">Z</text><text x="110" y="272" textAnchor="middle" fontFamily="Georgia, serif" fontWeight="700" fontSize="18" fill="#f6dfb2" opacity="0.9">1</text><text x="143.3" y="272" textAnchor="middle" fontFamily="Georgia, serif" fontWeight="700" fontSize="18" fill="#f6dfb2" opacity="0.9">2</text><text x="176.6" y="272" textAnchor="middle" fontFamily="Georgia, serif" fontWeight="700" fontSize="18" fill="#f6dfb2" opacity="0.9">3</text><text x="209.9" y="272" textAnchor="middle" fontFamily="Georgia, serif" fontWeight="700" fontSize="18" fill="#f6dfb2" opacity="0.9">4</text><text x="243.2" y="272" textAnchor="middle" fontFamily="Georgia, serif" fontWeight="700" fontSize="18" fill="#f6dfb2" opacity="0.9">5</text><text x="276.5" y="272" textAnchor="middle" fontFamily="Georgia, serif" fontWeight="700" fontSize="18" fill="#f6dfb2" opacity="0.9">6</text><text x="309.8" y="272" textAnchor="middle" fontFamily="Georgia, serif" fontWeight="700" fontSize="18" fill="#f6dfb2" opacity="0.9">7</text><text x="343.1" y="272" textAnchor="middle" fontFamily="Georgia, serif" fontWeight="700" fontSize="18" fill="#f6dfb2" opacity="0.9">8</text><text x="376.4" y="272" textAnchor="middle" fontFamily="Georgia, serif" fontWeight="700" fontSize="18" fill="#f6dfb2" opacity="0.9">9</text><text x="409.7" y="272" textAnchor="middle" fontFamily="Georgia, serif" fontWeight="700" fontSize="18" fill="#f6dfb2" opacity="0.9">0</text><text x="260" y="302" textAnchor="middle" fontFamily="Georgia, serif" fontWeight="700" fontSize="17" letterSpacing="5" fill="#f6dfb2">GOODBYE</text><text x="92" y="58" textAnchor="middle" fontFamily="Georgia, serif" fontWeight="700" fontSize="24" fill="#ffb347">YES</text><text x="428" y="58" textAnchor="middle" fontFamily="Georgia, serif" fontWeight="700" fontSize="24" fill="#ffb347">NO</text><g transform="translate(46 46)" stroke="#ffb347" strokeWidth="2.4" strokeLinecap="round" fill="none"><circle r="9"/><line x1="14" y1="0" x2="20" y2="0"/><line x1="9.9" y1="9.9" x2="14.1" y2="14.1"/><line x1="0" y1="14" x2="0" y2="20"/><line x1="-9.9" y1="9.9" x2="-14.1" y2="14.1"/><line x1="-14" y1="0" x2="-20" y2="0"/><line x1="-9.9" y1="-9.9" x2="-14.1" y2="-14.1"/><line x1="-0" y1="-14" x2="-0" y2="-20"/><line x1="9.9" y1="-9.9" x2="14.1" y2="-14.1"/></g><path transform="translate(474 46)" d="M6 -16 A16 16 0 1 0 6 16 A12 12 0 1 1 6 -16 Z" fill="#ffb347"/><text x="260" y="44" textAnchor="middle" fontFamily="Georgia, serif" fontStyle="italic" fontSize="15" fill="#c9a66b" opacity="0.9">the spirit board</text><g className="planchette"><path d="M0 -34 C20 -26 30 -2 22 26 C18 38 10 44 0 44 C-10 44 -18 38 -22 26 C-30 -2 -20 -26 0 -34 Z" fill="#ffb347" stroke="#7a3f08" strokeWidth="3"/><circle cx="0" cy="2" r="11" fill="#2b1d12" stroke="#7a3f08" strokeWidth="3"/><circle cx="0" cy="2" r="7" fill="#fff2a8" opacity="0.35"/></g>
    </svg>
  );
}

/** A raven perched and facing left. The group `.raven-head` is the part that turns. Added for Requirement 9. */
export function Raven({ className = "" }: ArtProps) {
  return (
    <svg className={`art ${className}`} viewBox="0 0 90 70" aria-hidden="true" focusable="false">
      <path d="M68 42 L88 56 L72 54 L66 50 Z" fill="#0a0716"/><path d="M12 40 C18 26 36 20 54 26 C68 31 74 42 66 50 C54 58 30 58 18 50 C14 47 12 44 12 40 Z" fill="#0a0716"/><path d="M26 36 C36 30 52 32 60 42 C50 40 38 42 26 36 Z" fill="#2a1f4a"/><path d="M40 52 L40 64 M52 52 L52 64" fill="none" stroke="#3a2f55" strokeWidth="2.4" strokeLinecap="round"/><path d="M34 64 L46 64 M46 64 L58 64" fill="none" stroke="#3a2f55" strokeWidth="2.4" strokeLinecap="round"/><g className="raven-head"><path d="M20 38 C16 30 18 20 26 16 C34 14 38 22 36 30 C35 34 30 38 26 40 Z" fill="#0a0716"/><circle cx="24" cy="22" r="11" fill="#0a0716"/><path d="M14 22 L1 26 L14 28 Z" fill="#4a3f66"/><circle cx="20" cy="20" r="2.2" fill="#ffd54a"/><circle cx="19.4" cy="19.4" r="0.8" fill="#0a0716"/></g>
    </svg>
  );
}

/** A pair of glowing eyes, for a dark gap in the scenery. Added for Requirement 9. */
export function Eyes({ className = "" }: ArtProps) {
  return (
    <svg className={`art ${className}`} viewBox="0 0 60 24" aria-hidden="true" focusable="false">
      <ellipse cx="14" cy="12" rx="12" ry="9" fill="#ffd54a" opacity="0.18"/><ellipse cx="46" cy="12" rx="12" ry="9" fill="#ffd54a" opacity="0.18"/><ellipse cx="14" cy="12" rx="7" ry="4.6" fill="#ffd54a"/><ellipse cx="46" cy="12" rx="7" ry="4.6" fill="#ffd54a"/><ellipse cx="14" cy="12" rx="1.6" ry="4.2" fill="#0a0716"/><ellipse cx="46" cy="12" rx="1.6" ry="4.2" fill="#0a0716"/>
    </svg>
  );
}
