import type { ReactNode } from 'react';
import { cn } from '../lib/utils';
import { Card } from './ui/card';

/** A titled card used across the workspace tabs. */
export function Section({
  title,
  children,
  aside,
  className,
  testId,
  id,
}: {
  title: ReactNode;
  children: ReactNode;
  aside?: ReactNode;
  className?: string;
  testId?: string;
  id?: string;
}) {
  return (
    <Card className={cn('p-5', className)} data-testid={testId}>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <h2 id={id} className="text-base font-semibold">
          {title}
        </h2>
        {aside}
      </div>
      {children}
    </Card>
  );
}

export function BulletList({ items, empty }: { items: string[]; empty?: ReactNode }) {
  if (!items.length) return <p className="text-sm text-muted">{empty}</p>;
  return (
    <ul className="flex list-disc flex-col gap-1.5 ps-5 text-sm leading-relaxed">
      {items.map((x, i) => (
        <li key={`${i}-${x}`} dir="auto">
          {x}
        </li>
      ))}
    </ul>
  );
}
