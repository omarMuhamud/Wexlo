import { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { prefersReducedMotion } from "../lib/motion";

const COLORS = ["#c6f135", "#2dd4bf", "#f5c518", "#a78bfa", "#ff8a5c"];

/** Brief confetti burst + message when a goal crosses a milestone. */
export function Celebrate({ message, onDone }: { message: string; onDone: () => void }) {
  const [pieces] = useState(() =>
    Array.from({ length: prefersReducedMotion() ? 0 : 36 }, (_, i) => ({
      left: 50 + (Math.random() - 0.5) * 30,
      dx: (Math.random() - 0.5) * 520,
      dy: -(180 + Math.random() * 260),
      rot: Math.random() * 720 - 360,
      color: COLORS[i % COLORS.length],
      delay: Math.random() * 120,
    })),
  );
  useEffect(() => {
    const id = setTimeout(onDone, 2600);
    return () => clearTimeout(id);
  }, [onDone]);
  return createPortal(
    <div className="pointer-events-none fixed inset-0 z-[60] flex items-center justify-center" role="status" aria-live="polite">
      {pieces.map((p, i) => (
        <span key={i} className="confetti" style={{
          left: `${p.left}%`, background: p.color, animationDelay: `${p.delay}ms`,
          ["--dx" as string]: `${p.dx}px`, ["--dy" as string]: `${p.dy}px`, ["--rot" as string]: `${p.rot}deg`,
        }} />
      ))}
      <div className="glass animate-pop !px-6 !py-4 text-center font-display text-xl font-bold text-lime shadow-[0_0_60px_rgb(198_241_53/0.25)]">{message}</div>
    </div>,
    document.body,
  );
}
