// A text deliverable (PR kit, landing/email, outreach draft) that can be edited and undone.
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useId, useState, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { api } from '../lib/api';
import { errorText, keys } from '../lib/queries';
import type { Artifacts } from '../lib/types';
import { cn } from '../lib/utils';
import { textKeyId } from '../lib/workspace';
import { IconPencil, IconUndo } from './icons';
import { Button } from './ui/button';
import { Input, Textarea } from './ui/input';
import { useToast } from './ui/toast';

/** Write a value at a dotted path ("partners.0.outreach_draft") into the artifacts. */
// eslint-disable-next-line react-refresh/only-export-components
export function setArtifactText(arts: Artifacts, key: string, value: string): Artifacts {
  const [sec, ...rest] = key.split('.');
  const root = { ...arts } as Record<string, unknown>;
  if (sec === 'partners' && rest.length === 2) {
    const block = { ...((root.partners as Record<string, unknown>) ?? {}) };
    const list = [...((block.partners as Record<string, unknown>[]) ?? [])];
    const i = Number(rest[0]);
    if (list[i]) list[i] = { ...list[i], [rest[1]]: value };
    block.partners = list;
    root.partners = block;
  } else {
    root[sec] = { ...((root[sec] as Record<string, unknown>) ?? {}), [rest[0]]: value };
  }
  return root as Artifacts;
}

export function EditableText({
  campaignId,
  textKey,
  value,
  label,
  multiline = false,
  rows = 6,
  className,
  render,
  headingLevel = 'h3',
}: {
  campaignId: string;
  textKey: string;
  value: string;
  label: ReactNode;
  multiline?: boolean;
  rows?: number;
  className?: string;
  /** Custom display of the value when not editing. */
  render?: (v: string) => ReactNode;
  headingLevel?: 'h3' | 'h4';
}) {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const toast = useToast();
  const id = useId();
  const kid = textKeyId(textKey);
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(value);
  // Undo survives reloads: the backend lists text keys that have edit history.
  const [canUndo, setCanUndo] = useState(
    () =>
      qc.getQueryData<Artifacts>(keys.artifacts(campaignId))?.text_can_undo?.includes(textKey) ??
      false,
  );

  const apply = (v: string, undo: boolean) => {
    qc.setQueryData<Artifacts>(keys.artifacts(campaignId), (old) => {
      if (!old) return old;
      const next = setArtifactText(old, textKey, v);
      const list = new Set(old.text_can_undo ?? []);
      if (undo) list.add(textKey);
      else list.delete(textKey);
      return { ...next, text_can_undo: [...list] };
    });
    setCanUndo(undo);
    // Compliance is re-checked after every edit: refetch so new findings show up.
    void qc.invalidateQueries({ queryKey: keys.artifacts(campaignId) });
  };
  const save = useMutation({
    mutationFn: (v: string) => api.editText(campaignId, { key: textKey, value: v }),
    onSuccess: (r) => {
      apply(r.value, r.can_undo);
      setEditing(false);
      toast(t('text.saved'), 'ok');
    },
    onError: (e) => toast(errorText(e, t('text.saveFailed')), 'danger'),
  });
  const undo = useMutation({
    mutationFn: () => api.editText(campaignId, { key: textKey, undo: true }),
    onSuccess: (r) => {
      apply(r.value, r.can_undo);
      toast(t('text.undone'), 'ok');
    },
    onError: (e) => {
      setCanUndo(false);
      toast(errorText(e, t('text.saveFailed')), 'danger');
    },
  });

  const H = headingLevel;
  return (
    <div className={cn('flex flex-col gap-2', className)} data-testid={`text-${kid}`}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <H id={`${id}-label`} className="text-sm font-semibold">
          {label}
        </H>
        <div className="flex flex-wrap gap-1.5">
          {!editing && (
            <Button
              size="sm"
              variant="secondary"
              data-testid={`edit-text-${kid}`}
              aria-describedby={`${id}-label`}
              onClick={() => {
                setDraft(value);
                setEditing(true);
              }}
            >
              <IconPencil className="size-3.5" /> {t('common.edit')}
            </Button>
          )}
          <Button
            size="sm"
            variant="secondary"
            data-testid={`undo-text-${kid}`}
            aria-describedby={`${id}-label`}
            disabled={!canUndo || undo.isPending}
            onClick={() => undo.mutate()}
          >
            <IconUndo className="size-3.5" /> {t('common.undo')}
          </Button>
        </div>
      </div>
      {editing ? (
        <div className="flex flex-col gap-2">
          {multiline ? (
            <Textarea
              aria-labelledby={`${id}-label`}
              data-testid={`input-text-${kid}`}
              dir="auto"
              rows={rows}
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              autoFocus
            />
          ) : (
            <Input
              aria-labelledby={`${id}-label`}
              data-testid={`input-text-${kid}`}
              dir="auto"
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              autoFocus
            />
          )}
          <div className="flex flex-wrap gap-2">
            <Button
              size="sm"
              data-testid={`save-text-${kid}`}
              disabled={save.isPending}
              onClick={() => save.mutate(draft)}
            >
              {t('common.save')}
            </Button>
            <Button size="sm" variant="secondary" onClick={() => setEditing(false)}>
              {t('common.cancel')}
            </Button>
          </div>
        </div>
      ) : render ? (
        render(value)
      ) : (
        <p className={cn('text-sm leading-relaxed', multiline && 'whitespace-pre-wrap')} dir="auto">
          {value || <span className="text-muted">{t('common.notGiven')}</span>}
        </p>
      )}
    </div>
  );
}
