// AI engine status light (green running / amber stopped / red not installed).
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router-dom';
import { useSystem } from '../lib/queries';
import { useStartEngine } from '../lib/useStartEngine';
import { cn } from '../lib/utils';
import { Button } from './ui/button';
import { Tooltip } from './ui/tooltip';

type EngineState = 'running' | 'stopped' | 'notInstalled' | 'checking';

export function EngineLight({ compact = false }: { compact?: boolean }) {
  const { t } = useTranslation();
  const sys = useSystem();
  const start = useStartEngine();
  const o = sys.data?.ollama;
  const state: EngineState = !o
    ? 'checking'
    : o.running
      ? 'running'
      : o.installed
        ? 'stopped'
        : 'notInstalled';
  const dot = {
    running: 'bg-ok',
    stopped: 'bg-warn',
    notInstalled: 'bg-danger',
    checking: 'bg-border-strong',
  }[state];
  const hint = {
    running: t('engine.runningHint'),
    stopped: t('engine.stoppedHint'),
    notInstalled: t('engine.notInstalledHint'),
    checking: t('engine.checking'),
  }[state];
  const label = {
    running: t('engine.running'),
    stopped: t('engine.stopped'),
    notInstalled: t('engine.notInstalled'),
    checking: t('engine.checking'),
  }[state];
  return (
    <div data-testid="engine-light" data-state={state} className="flex items-center gap-2">
      <Tooltip content={hint}>
        <span
          tabIndex={0}
          className={cn(
            'inline-flex items-center gap-2 rounded-full border border-border bg-surface px-3 py-1 text-sm',
            compact && 'py-0.5',
          )}
        >
          <span className={cn('size-2.5 rounded-full', dot)} aria-hidden="true" />
          <span className="text-muted">{t('engine.label')}:</span>
          <span className="font-medium text-text">{label}</span>
        </span>
      </Tooltip>
      {state === 'stopped' && (
        <Button
          size="sm"
          variant="secondary"
          onClick={() => start.mutate()}
          disabled={start.isPending}
          data-testid="engine-start"
        >
          {start.isPending ? t('engine.starting') : t('engine.start')}
        </Button>
      )}
      {state === 'notInstalled' && (
        <Button size="sm" variant="secondary" asChild>
          <Link to="/setup">{t('engine.install')}</Link>
        </Button>
      )}
    </div>
  );
}
