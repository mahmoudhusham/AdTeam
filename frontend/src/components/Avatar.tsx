// Generic illustrated avatars for agents: simple shapes keyed by the agent's `avatar`
// field. Never photos or likenesses of people (SPEC §8).
import type { ReactNode } from 'react';
import { cn } from '../lib/utils';

const GLYPHS: Record<string, ReactNode> = {
  compass: (
    <>
      <circle cx="12" cy="12" r="8" />
      <path d="M15.5 8.5l-2 5-5 2 2-5z" />
    </>
  ),
  magnifier: (
    <>
      <circle cx="10.5" cy="10.5" r="5.5" />
      <path d="M15 15l5 5" />
    </>
  ),
  chess: (
    <>
      <path d="M9 20h6M8 17h8l-1-4H9zM10 13l-1-5h6l-1 5" />
      <circle cx="12" cy="5.5" r="1.8" />
    </>
  ),
  spark: <path d="M12 3l2 6.5L20.5 12 14 14l-2 7-2-7-6.5-2L10 9.5z" />,
  pen: (
    <>
      <path d="M5 19l1.5-5L16 4.5l3.5 3.5L10 17.5z" />
      <path d="M13.5 7l3.5 3.5" />
    </>
  ),
  palette: (
    <>
      <path d="M12 4a8 8 0 100 16c1.2 0 1.8-.8 1.4-1.8-.5-1.2.3-2.2 1.6-2.2H17a3 3 0 003-3c0-5-3.6-9-8-9z" />
      <circle cx="8" cy="11" r="1" />
      <circle cx="11" cy="7.5" r="1" />
      <circle cx="15.5" cy="8.5" r="1" />
    </>
  ),
  chart: (
    <>
      <path d="M4 20h16" />
      <path d="M7 17v-5M12 17V7M17 17v-8" />
    </>
  ),
  handshake: (
    <>
      <path d="M3 11l4-4 4 2 3-2 7 4" />
      <path d="M7 15l3 3 2-1 2 2 3-3-5-5" />
      <path d="M3 11l4 4" />
    </>
  ),
  shield: (
    <>
      <path d="M12 3l7 3v5c0 4.5-3 8-7 10-4-2-7-5.5-7-10V6z" />
      <path d="M9.5 12l2 2 3.5-4" />
    </>
  ),
  check: (
    <>
      <rect x="5" y="4" width="14" height="16" rx="2" />
      <path d="M8.5 12l2.2 2.2L15.5 9.5" />
    </>
  ),
  graph: <path d="M4 18l5-6 4 3 7-9M15 6h5v5" />,
  target: (
    <>
      <circle cx="12" cy="12" r="8" />
      <circle cx="12" cy="12" r="4.5" />
      <circle cx="12" cy="12" r="1" />
    </>
  ),
  chat: <path d="M5 5h14v10H10l-4 4v-4H5z" />,
  clapper: (
    <>
      <rect x="4" y="9" width="16" height="11" rx="1.5" />
      <path d="M4 9l15-4 1 3.5M8.5 7.8l2 3M13.5 6.5l2 3" />
    </>
  ),
  megaphone: (
    <>
      <path d="M4 10v4h3l8 4V6L7 10z" />
      <path d="M7 14l1.5 5h2.5L10 15" />
      <path d="M18 10.5v3" />
    </>
  ),
  gear: (
    <>
      <circle cx="12" cy="12" r="3" />
      <path d="M12 3v2.5M12 18.5V21M3 12h2.5M18.5 12H21M5.6 5.6l1.8 1.8M16.6 16.6l1.8 1.8M5.6 18.4l1.8-1.8M16.6 7.4l1.8-1.8" />
    </>
  ),
  loop: (
    <>
      <path d="M4 12a8 8 0 0113.7-5.7L20 8.5" />
      <path d="M20 4v4.5h-4.5" />
      <path d="M20 12a8 8 0 01-13.7 5.7L4 15.5" />
      <path d="M4 20v-4.5h4.5" />
    </>
  ),
};

/** Soft background hues; all pass AA with the accent-ink glyph colour. */
const HUES: Record<string, string> = {
  compass: 'bg-accent-soft',
  magnifier: 'bg-surface-2',
  chess: 'bg-accent-soft',
  spark: 'bg-warn-soft',
  pen: 'bg-surface-2',
  palette: 'bg-warn-soft',
  chart: 'bg-surface-2',
  handshake: 'bg-accent-soft',
  shield: 'bg-surface-2',
  check: 'bg-ok-soft',
  graph: 'bg-accent-soft',
};

export function Avatar({
  kind,
  label,
  size = 'md',
  className,
}: {
  kind: string;
  label?: string;
  size?: 'sm' | 'md' | 'lg';
  className?: string;
}) {
  const glyph = GLYPHS[kind] ?? GLYPHS.gear;
  const dims = size === 'sm' ? 'size-8' : size === 'lg' ? 'size-14' : 'size-11';
  return (
    <span
      role={label ? 'img' : undefined}
      aria-label={label}
      aria-hidden={label ? undefined : true}
      className={cn(
        'inline-grid shrink-0 place-items-center rounded-full border border-border text-accent-ink',
        HUES[kind] ?? 'bg-surface-2',
        dims,
        className,
      )}
    >
      <svg
        viewBox="0 0 24 24"
        className="size-[55%]"
        fill="none"
        stroke="currentColor"
        strokeWidth={1.7}
        strokeLinecap="round"
        strokeLinejoin="round"
        aria-hidden="true"
      >
        {glyph}
      </svg>
    </span>
  );
}
