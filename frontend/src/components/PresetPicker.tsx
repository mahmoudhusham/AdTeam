import { useTranslation } from 'react-i18next';
import type { SystemInfo } from '../lib/types';
import { cn } from '../lib/utils';
import { Badge } from './ui/badge';

export function PresetPicker({
  sys,
  value,
  onPick,
  testPrefix,
}: {
  sys: SystemInfo;
  value: string;
  onPick: (name: string) => void;
  testPrefix: string;
}) {
  const { t } = useTranslation();
  return (
    <div role="radiogroup" className="grid gap-3 sm:grid-cols-3">
      {Object.entries(sys.presets).map(([name, p]) => {
        const selected = value === name;
        return (
          <button
            key={name}
            type="button"
            role="radio"
            aria-checked={selected}
            data-testid={`${testPrefix}${name}`}
            onClick={() => onPick(name)}
            className={cn(
              'flex flex-col gap-1 rounded-xl border p-4 text-start transition-colors',
              selected
                ? 'border-accent bg-accent-soft'
                : 'border-border bg-surface hover:border-border-strong',
            )}
          >
            <span className="flex flex-wrap items-center gap-2 font-semibold">
              {p.label || name}
              {sys.hardware.recommended_preset === name && (
                <Badge tone="accent">{t('setup.hardware.recommendedBadge')}</Badge>
              )}
            </span>
            <span className="text-sm leading-relaxed text-muted">{p.description}</span>
          </button>
        );
      })}
    </div>
  );
}
