import { fmt, toCents } from "../lib/money";

/** Saved-over-time curve toward the target, with the target date marked. */
export function ProjectionChart({ points, target, targetDate, tone }: {
  points: [string, number][];
  target: number;
  targetDate: string;
  tone: string;
}) {
  const W = 560, H = 180, padL = 8, padR = 8, padT = 16, padB = 26;
  if (points.length < 2) return null;
  const t0 = new Date(points[0][0]).getTime();
  const tEnd = Math.max(new Date(points.at(-1)![0]).getTime(), new Date(targetDate).getTime());
  const span = Math.max(1, tEnd - t0);
  const x = (iso: string) => padL + ((new Date(iso).getTime() - t0) / span) * (W - padL - padR);
  const y = (v: number) => padT + (1 - v / target) * (H - padT - padB);
  const line = points.map(([d, v], i) => `${i ? "L" : "M"} ${x(d).toFixed(1)} ${y(v).toFixed(1)}`).join(" ");
  const area = `${line} L ${x(points.at(-1)![0]).toFixed(1)} ${H - padB} L ${x(points[0][0]).toFixed(1)} ${H - padB} Z`;
  const tx = x(targetDate);
  const finish = points.at(-1)!;
  const late = new Date(finish[0]) > new Date(targetDate);
  const label = (iso: string) => new Date(`${iso}T00:00:00`).toLocaleDateString("en-US", { month: "short", year: "2-digit" });

  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="h-auto w-full overflow-visible" role="img"
      aria-label={`Reaches ${fmt(toCents(target))} in ${label(finish[0])}; target ${label(targetDate)}`}>
      <defs>
        <linearGradient id="proj-fill" x1="0" x2="0" y1="0" y2="1">
          <stop offset="0%" stopColor={tone} stopOpacity="0.35" />
          <stop offset="100%" stopColor={tone} stopOpacity="0" />
        </linearGradient>
      </defs>
      <line x1={padL} x2={W - padR} y1={y(target)} y2={y(target)} stroke="#f2f5f9" strokeOpacity="0.15" strokeDasharray="4 6" />
      <text x={W - padR} y={y(target) - 6} textAnchor="end" className="fill-muted text-[11px]">{fmt(toCents(target), { whole: true })}</text>
      <line x1={tx} x2={tx} y1={padT} y2={H - padB} stroke={late ? "#ff6b6b" : "#f2f5f9"} strokeOpacity="0.5" strokeDasharray="3 4" />
      <text x={tx} y={H - 8} textAnchor={tx > W - 70 ? "end" : tx < 70 ? "start" : "middle"} className={`text-[11px] ${late ? "fill-coral" : "fill-muted"}`}>Target {label(targetDate)}</text>
      <path d={area} fill="url(#proj-fill)" style={{ transition: "d 0.4s ease" }} />
      <path d={line} fill="none" stroke={tone} strokeWidth="2.5" strokeLinejoin="round" style={{ transition: "d 0.4s ease", filter: `drop-shadow(0 0 6px ${tone}88)` }} />
      <circle cx={x(finish[0])} cy={y(finish[1])} r="5" fill={tone} style={{ transition: "cx 0.4s ease, cy 0.4s ease" }} />
    </svg>
  );
}
