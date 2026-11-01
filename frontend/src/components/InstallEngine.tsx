// "Install the free AI engine": asks first (with the download size), downloads the official
// Ollama installer with progress, then opens it.
import { useQueryClient } from '@tanstack/react-query';
import { useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { api, eventSource } from '../lib/api';
import { fmtGB } from '../lib/format';
import { keys } from '../lib/queries';
import { IconDownload } from './icons';
import { Button } from './ui/button';
import { Dialog } from './ui/dialog';
import { Message } from './ui/misc';
import { Progress } from './ui/progress';

type State = 'idle' | 'asking' | 'running' | 'opened' | 'saved' | 'failed';

export function InstallEngine() {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const [state, setState] = useState<State>('idle');
  const [size, setSize] = useState<number | null>(null);
  const [pct, setPct] = useState<number | null>(null);
  const [path, setPath] = useState('');
  const es = useRef<EventSource | null>(null);
  useEffect(() => () => es.current?.close(), []);

  const ask = async () => {
    setState('asking');
    try {
      setSize((await api.installerInfo()).size_mb);
    } catch {
      setSize(null);
    }
  };
  const start = () => {
    setState('running');
    setPct(null);
    const src = eventSource('/api/ollama/install');
    es.current = src;
    src.onmessage = (m) => {
      const d = JSON.parse(m.data);
      if (d.status === 'error') {
        src.close();
        setState('failed');
      } else if (d.done) {
        src.close();
        setPath(d.path ?? '');
        setState(d.launched ? 'opened' : 'saved');
        void qc.invalidateQueries({ queryKey: keys.system });
      } else if (d.percent !== null && d.percent !== undefined) setPct(d.percent);
    };
    src.onerror = () => {
      src.close();
      setState((s) => (s === 'running' ? 'failed' : s));
    };
  };

  return (
    <div className="flex flex-col gap-3" data-testid="install-engine">
      {state === 'running' ? (
        <div className="flex flex-col gap-1">
          <Progress
            value={pct ?? 0}
            label={t('install.downloading')}
            testId="install-engine-progress"
            valueText={pct === null ? undefined : `${Math.round(pct)}%`}
          />
          <p className="text-xs text-muted tabular-nums">
            {pct === null ? t('install.starting') : t('install.progress', { pct: Math.round(pct) })}
          </p>
        </div>
      ) : state === 'opened' || state === 'saved' ? (
        <Message tone="ok" testId="install-engine-done" title={t(`install.${state}`)}>
          {t('install.next')}
          {state === 'saved' && path && (
            <span className="mt-1 block text-xs" dir="ltr">
              {path}
            </span>
          )}
        </Message>
      ) : (
        <Button
          onClick={() => void ask()}
          data-testid="install-engine-start"
          className="self-start"
        >
          <IconDownload className="size-4" />
          {state === 'failed' ? t('install.retry') : t('install.button')}
        </Button>
      )}
      {state === 'failed' && <p className="text-sm text-danger">{t('install.failed')}</p>}
      <Dialog
        open={state === 'asking'}
        onOpenChange={(o) => !o && setState('idle')}
        title={t('install.confirmTitle')}
        description={
          size
            ? t('install.confirmBody', { size: fmtGB(size * 1e6) })
            : t('install.confirmBodyNoSize')
        }
        testId="install-engine-confirm"
        footer={
          <>
            <Button variant="ghost" onClick={() => setState('idle')}>
              {t('common.cancel')}
            </Button>
            <Button onClick={start} data-testid="install-engine-yes">
              {t('install.yes')}
            </Button>
          </>
        }
      />
    </div>
  );
}
