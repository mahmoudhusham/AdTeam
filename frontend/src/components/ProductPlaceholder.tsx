import { cn } from '../lib/utils';

/** Neutral product graphic used until photo upload arrives. */
export function ProductPlaceholder({ label, className }: { label: string; className?: string }) {
  return (
    <div
      role="img"
      aria-label={label}
      className={cn(
        'grid place-items-center overflow-hidden bg-accent-soft text-accent',
        className,
      )}
    >
      <svg viewBox="0 0 120 80" className="h-3/4 w-auto" aria-hidden="true">
        <rect x="38" y="18" width="44" height="52" rx="8" fill="currentColor" opacity="0.18" />
        <rect x="46" y="10" width="28" height="10" rx="3" fill="currentColor" opacity="0.32" />
        <path
          d="M48 38h24M48 47h16"
          stroke="currentColor"
          strokeWidth="3"
          strokeLinecap="round"
          opacity="0.5"
        />
        <circle cx="94" cy="24" r="6" fill="currentColor" opacity="0.22" />
        <circle cx="24" cy="58" r="9" fill="currentColor" opacity="0.14" />
      </svg>
    </div>
  );
}
