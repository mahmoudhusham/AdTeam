import type { HTMLAttributes, ReactNode } from 'react';
import { cn } from '../../lib/utils';
import { Button } from './button';

export function Skeleton({ className, ...props }: HTMLAttributes<HTMLDivElement>) {
  return <div aria-hidden="true" className={cn('skeleton', className)} {...props} />;
}

type MsgTone = 'info' | 'ok' | 'warn' | 'danger';
const msgTones: Record<MsgTone, string> = {
  info: 'bg-accent-soft text-accent-ink',
  ok: 'bg-ok-soft text-ok',
  warn: 'bg-warn-soft text-warn',
  danger: 'bg-danger-soft text-danger',
};

/** Inline message. Errors should always say what to do, with an action where possible. */
export function Message({
  tone = 'info',
  title,
  children,
  action,
  className,
  testId,
}: {
  tone?: MsgTone;
  title?: ReactNode;
  children?: ReactNode;
  action?: ReactNode;
  className?: string;
  testId?: string;
}) {
  return (
    <div
      role={tone === 'danger' ? 'alert' : 'status'}
      data-testid={testId}
      className={cn(
        'flex flex-wrap items-center gap-3 rounded-xl px-4 py-3 text-sm',
        msgTones[tone],
        className,
      )}
    >
      <div className="min-w-0 flex-1">
        {title && <p className="font-semibold">{title}</p>}
        {children && <div className={cn(title ? 'mt-0.5' : '', 'leading-relaxed')}>{children}</div>}
      </div>
      {action}
    </div>
  );
}

export function EmptyState({
  icon,
  title,
  body,
  action,
  className,
}: {
  icon?: ReactNode;
  title: ReactNode;
  body?: ReactNode;
  action?: ReactNode;
  className?: string;
}) {
  return (
    <div
      className={cn(
        'flex flex-col items-center gap-3 rounded-xl border border-dashed border-border-strong bg-surface px-6 py-12 text-center',
        className,
      )}
    >
      {icon && <div className="text-accent">{icon}</div>}
      <h3 className="text-base font-semibold text-text">{title}</h3>
      {body && <p className="max-w-prose text-sm leading-relaxed text-muted">{body}</p>}
      {action}
    </div>
  );
}

export function ErrorMessage({
  message,
  onRetry,
  retryLabel,
}: {
  message: string;
  onRetry?: () => void;
  retryLabel: string;
}) {
  return (
    <Message
      tone="danger"
      action={
        onRetry && (
          <Button size="sm" variant="secondary" onClick={onRetry}>
            {retryLabel}
          </Button>
        )
      }
    >
      {message}
    </Message>
  );
}

export function SectionTitle({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <h2 className={cn('text-sm font-semibold tracking-wide text-muted uppercase', className)}>
      {children}
    </h2>
  );
}
