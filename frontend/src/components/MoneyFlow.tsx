import { type Cents, fmt } from "../lib/money";
import { prefersReducedMotion } from "../lib/motion";

export type FlowOut = { label: string; cents: Cents; tone: string };

/**
 * Money flow ribbon: income on the left splits into bands whose
 * thickness is proportional to each outflow. Dots travel along each
 * band so you can see money move (hidden under reduced motion).
 */
export function MoneyFlow({ income, outs }: { income: Cents; outs: FlowOut[] }) {
  const W = 640;
  const LABEL_GAP = 36; // min vertical space per label so small bands stay readable
  const H = Math.max(210, outs.length * LABEL_GAP);
  const gap = 14;
  const left = 110;
  const right = W - 150;
  const total = outs.reduce((s, o) => s + o.cents, 0) || 1;
  const usable = H - gap * (outs.length - 1);
  const motion = !prefersReducedMotion();

  let yIn = (H - usable * 0.86) / 2; // income bar is a bit tighter
  let yOut = 0;
  const bands = outs.map((o) => {
    const hOut = (usable * o.cents) / total;
    const hIn = hOut * 0.86;
    const band = { ...o, y0: yIn, h0: hIn, y1: yOut, h1: hOut };
    yIn += hIn;
    yOut += hOut + gap;
    return band;
  });

  // Labels sit at each band's center, nudged apart when bands are thin.
  const labelY: number[] = [];
  bands.forEach((b, i) => {
    const want = b.y1 + b.h1 / 2;
    labelY.push(i === 0 ? Math.max(want, LABEL_GAP / 2) : Math.max(want, labelY[i - 1] + LABEL_GAP));
  });
  const overflow = (labelY.at(-1) ?? 0) - (H - LABEL_GAP / 2);
  if (overflow > 0) {
    for (let i = labelY.length - 1; i >= 0; i--) {
      const limit = i === labelY.length - 1 ? H - LABEL_GAP / 2 : labelY[i + 1] - LABEL_GAP;
      labelY[i] = Math.min(labelY[i], limit);
    }
  }

  const path = (b: (typeof bands)[number]) => {
    const mid = (left + right) / 2;
    return [
      `M ${left} ${b.y0}`,
      `C ${mid} ${b.y0}, ${mid} ${b.y1}, ${right} ${b.y1}`,
      `L ${right} ${b.y1 + b.h1}`,
      `C ${mid} ${b.y1 + b.h1}, ${mid} ${b.y0 + b.h0}, ${left} ${b.y0 + b.h0}`,
      "Z",
    ].join(" ");
  };
  const centerLine = (b: (typeof bands)[number]) => {
    const mid = (left + right) / 2;
    const a = b.y0 + b.h0 / 2;
    const z = b.y1 + b.h1 / 2;
    return `M ${left} ${a} C ${mid} ${a}, ${mid} ${z}, ${right} ${z}`;
  };

  return (
    <figure className="w-full">
      <svg viewBox={`0 0 ${W} ${H}`} className="h-auto w-full overflow-visible" role="img"
        aria-label={`Income ${fmt(income)} split into ${outs.map((o) => `${o.label} ${fmt(o.cents)}`).join(", ")}`}>
        <defs>
          {bands.map((b, i) => (
            <linearGradient key={i} id={`flow-${i}`} x1="0" x2="1">
              <stop offset="0%" stopColor="#f2f5f9" stopOpacity="0.18" />
              <stop offset="100%" stopColor={b.tone} stopOpacity="0.75" />
            </linearGradient>
          ))}
        </defs>

        <rect x={left - 8} y={bands[0]?.y0 ?? 0} width="8" rx="3"
          height={(bands.at(-1)?.y0 ?? 0) + (bands.at(-1)?.h0 ?? 0) - (bands[0]?.y0 ?? 0)} fill="#f2f5f9" opacity="0.9" />
        <text x={left - 18} y={H / 2 - 8} textAnchor="end" className="fill-muted text-[12px]">Income</text>
        <text x={left - 18} y={H / 2 + 12} textAnchor="end" className="fill-ink font-display text-[17px] font-bold">{fmt(income, { whole: true })}</text>

        <g className="flow-reveal">
          {bands.map((b, i) => (
            <path key={i} d={path(b)} fill={`url(#flow-${i})`} />
          ))}
          {motion &&
            bands.map((b, i) =>
              [0, 1, 2].map((k) => (
                <circle key={`${i}-${k}`} r="2.2" fill={b.tone} opacity="0.9">
                  <animateMotion dur={`${3.2 + i * 0.5}s`} begin={`-${k * 1.1 + i * 0.3}s`} repeatCount="indefinite" path={centerLine(b)} />
                </circle>
              )),
            )}
        </g>

        {bands.map((b, i) => (
          <g key={i}>
            <rect x={right} y={b.y1} width="6" height={Math.max(2, b.h1)} rx="3" fill={b.tone} />
            {Math.abs(labelY[i] - (b.y1 + b.h1 / 2)) > 2 && (
              <path d={`M ${right + 8} ${b.y1 + b.h1 / 2} L ${right + 13} ${labelY[i] + 3}`} stroke={b.tone} strokeOpacity="0.5" fill="none" />
            )}
            <text x={right + 16} y={labelY[i] - 4} className="fill-muted text-[12px]">{b.label}</text>
            <text x={right + 16} y={labelY[i] + 14} className="fill-ink font-display text-[15px] font-semibold">{fmt(b.cents, { whole: true })}</text>
          </g>
        ))}
      </svg>
    </figure>
  );
}
