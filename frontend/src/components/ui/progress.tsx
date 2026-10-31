import * as RP from '@radix-ui/react-progress';
import { cn } from '../../lib/utils';

export function Progress({
  value,
  label,
  className,
  testId,
  valueText,
}: {
  value: number; // 0..100
  label: string;
  className?: string;
  testId?: string;
  valueText?: string;
}) {
  const v = Math.max(0, Math.min(100, value));
  return (
    <RP.Root
      value={v}
      max={100}
      aria-label={label}
      aria-valuetext={valueText}
      data-testid={testId}
      data-value={Math.round(v)}
      className={cn('relative h-2.5 w-full overflow-hidden rounded-full bg-surface-2', className)}
    >
      <RP.Indicator
        className="h-full rounded-full bg-accent transition-[width] duration-500"
        style={{ width: `${v}%` }}
      />
    </RP.Root>
  );
}
