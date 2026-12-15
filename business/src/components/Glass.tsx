import clsx from "clsx";
import { type ReactNode, useRef } from "react";
import { prefersReducedMotion } from "../lib/motion";

/**
 * Glass card: blurred panel with a cursor-following spotlight.
 * `tilt` adds a gentle 3D lean toward the cursor (off under reduced motion).
 */
export function Glass({
  children,
  className,
  tilt = false,
  as: Tag = "section",
  style,
}: {
  children: ReactNode;
  className?: string;
  tilt?: boolean;
  as?: "section" | "div" | "article";
  style?: React.CSSProperties;
}) {
  const ref = useRef<HTMLElement>(null);

  function onMove(e: React.MouseEvent) {
    const el = ref.current;
    if (!el) return;
    const r = el.getBoundingClientRect();
    const x = (e.clientX - r.left) / r.width;
    const y = (e.clientY - r.top) / r.height;
    el.style.setProperty("--mx", `${x * 100}%`);
    el.style.setProperty("--my", `${y * 100}%`);
    if (tilt && !prefersReducedMotion()) {
      el.style.setProperty("--rx", `${(0.5 - y) * 6}deg`);
      el.style.setProperty("--ry", `${(x - 0.5) * 8}deg`);
    }
  }
  function onLeave() {
    const el = ref.current;
    if (!el) return;
    el.style.setProperty("--rx", "0deg");
    el.style.setProperty("--ry", "0deg");
  }

  return (
    <Tag
      ref={ref as never}
      onMouseMove={onMove}
      onMouseLeave={onLeave}
      style={style}
      className={clsx("glass", tilt && "glass-tilt", className)}
    >
      {children}
    </Tag>
  );
}
