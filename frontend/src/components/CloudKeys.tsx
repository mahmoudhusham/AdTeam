// Optional cloud keys (first-run setup and Settings). Keys are never shown again after saving.
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { api } from '../lib/api';
import { errorText, keys as qk, settingsKey, useSettings } from '../lib/queries';
import { Badge } from './ui/badge';
import { Button } from './ui/button';
import { Field, Input } from './ui/input';
import { Skeleton } from './ui/misc';
import { useToast } from './ui/toast';

type KeyName = 'FAL_KEY' | 'ANTHROPIC_API_KEY' | 'OPENAI_API_KEY';

export function CloudKeys({ testPrefix = 'key' }: { testPrefix?: string }) {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const toast = useToast();
  const q = useSettings();
  const [vals, setVals] = useState<Record<string, string>>({});
  const save = useMutation({
    mutationFn: (b: Record<string, string>) => api.saveKeys(b),
    onSuccess: (s, b) => {
      qc.setQueryData(settingsKey, s);
      void qc.invalidateQueries({ queryKey: qk.system });
      setVals({});
      toast(Object.values(b)[0] ? t('keys.saved') : t('keys.removed'), 'ok');
    },
    onError: (e) => toast(errorText(e, t('keys.failed')), 'danger'),
  });
  if (!q.data) return <Skeleton className="h-40" />;
  const entries = Object.entries(q.data.keys ?? {});
  return (
    <div className="flex flex-col gap-4">
      <p className="text-sm leading-relaxed text-muted">{t('keys.intro')}</p>
      {entries.map(([name, k]) => (
        <Field
          key={name}
          label={t(`keys.${name as KeyName}.label`)}
          hint={t(`keys.${name as KeyName}.hint`)}
          action={
            k.set ? (
              <Badge tone="ok" data-testid={`${testPrefix}-${name}-set`}>
                {t('keys.isSet')}
              </Badge>
            ) : undefined
          }
        >
          {({ id, describedBy }) => (
            <div className="flex flex-wrap gap-2">
              <Input
                id={id}
                aria-describedby={describedBy}
                type="password"
                autoComplete="off"
                spellCheck={false}
                dir="ltr"
                className="min-w-0 flex-1 basis-56"
                placeholder={k.set ? t('keys.placeholderSet') : t('keys.placeholder')}
                value={vals[name] ?? ''}
                onChange={(e) => setVals((v) => ({ ...v, [name]: e.target.value }))}
                data-testid={`${testPrefix}-${name}`}
              />
              <Button
                variant="secondary"
                disabled={!vals[name]?.trim() || save.isPending}
                onClick={() => save.mutate({ [name]: vals[name] })}
                data-testid={`${testPrefix}-${name}-save`}
              >
                {t('keys.save')}
              </Button>
              {k.saved && (
                <Button
                  variant="ghost"
                  disabled={save.isPending}
                  onClick={() => save.mutate({ [name]: '' })}
                >
                  {t('keys.remove')}
                </Button>
              )}
            </div>
          )}
        </Field>
      ))}
    </div>
  );
}
