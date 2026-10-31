// Compliance: every rule check and review flag; flagged items need a human tick before export.
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { IconAlert, IconCheck, IconX } from '../../components/icons';
import { Section } from '../../components/Section';
import { Badge } from '../../components/ui/badge';
import { Input } from '../../components/ui/input';
import { EmptyState, Message } from '../../components/ui/misc';
import { useToast } from '../../components/ui/toast';
import { api } from '../../lib/api';
import { errorText, keys } from '../../lib/queries';
import type { Artifacts, CampaignDetail, CheckStatus, ComplianceTicks } from '../../lib/types';
import { cn } from '../../lib/utils';
import {
  complianceItems,
  pendingItems,
  withPlatformNames,
  type ComplianceItem,
} from '../../lib/workspace';
import en from '../../locales/en.json';

const named = (s: string) => withPlatformNames(s, en.platforms);

function StatusMark({ status }: { status: CheckStatus }) {
  const { t } = useTranslation();
  const map = {
    pass: {
      tone: 'ok' as const,
      icon: <IconCheck className="size-3.5" />,
      label: t('compliance.pass'),
    },
    warn: {
      tone: 'warn' as const,
      icon: <IconAlert className="size-3.5" />,
      label: t('compliance.warn'),
    },
    block: {
      tone: 'danger' as const,
      icon: <IconX className="size-3.5" />,
      label: t('compliance.block'),
    },
  }[status] ?? { tone: 'neutral' as const, icon: null, label: status };
  return (
    <Badge tone={map.tone}>
      {map.icon}
      {map.label}
    </Badge>
  );
}

export function ComplianceTab({ campaign, arts }: { campaign: CampaignDetail; arts: Artifacts }) {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const toast = useToast();
  const items = complianceItems(arts.compliance);
  const ticks = arts.compliance_ticks ?? {};
  const pending = pendingItems(items, ticks);
  const review = arts.compliance?.review;

  const tick = useMutation({
    mutationFn: (v: { id: string; ticked: boolean; note?: string }) =>
      api.tick(campaign.id, v.id, { ticked: v.ticked, note: v.note }),
    onSuccess: (r) =>
      qc.setQueryData<Artifacts>(keys.artifacts(campaign.id), (old) =>
        old ? { ...old, compliance_ticks: r.compliance_ticks } : old,
      ),
    onError: (e) => toast(errorText(e, t('compliance.tickFailed')), 'danger'),
  });

  if (!items.length && !review) return <EmptyState title={t('compliance.empty')} />;

  const checks = items.filter((i) => i.source === 'check');
  const flags = items.filter((i) => i.source === 'review');

  return (
    <div className="flex flex-col gap-6">
      <Message
        tone={pending.length ? 'warn' : 'ok'}
        testId="compliance-pending"
        title={
          pending.length
            ? t('compliance.pending', { count: pending.length })
            : t('compliance.allClear')
        }
      >
        {pending.length ? t('compliance.pendingHint') : t('compliance.allClearHint')}
      </Message>

      {review && (
        <Section title={t('compliance.reviewTitle')}>
          <p className="text-sm font-medium" data-testid="review-counts">
            {t('compliance.reviewCounts', {
              blocks: t('compliance.blocking', {
                count: (review.flags ?? []).filter((f) => f.severity === 'block').length,
              }),
              warns: t('compliance.warnings', {
                count: (review.flags ?? []).filter((f) => f.severity !== 'block').length,
              }),
            })}
          </p>
          {review.summary && (
            <p className="mt-1 text-sm leading-relaxed text-muted" dir="auto">
              {t('compliance.ownWords', { text: named(review.summary) })}
            </p>
          )}
          <p className="mt-2 text-sm">
            <Badge tone={review.brand_voice_ok ? 'ok' : 'warn'}>
              {review.brand_voice_ok ? t('compliance.voiceOk') : t('compliance.voiceCheck')}
            </Badge>
          </p>
        </Section>
      )}

      {flags.length > 0 && (
        <Section title={t('compliance.flags')}>
          <ItemList
            items={flags}
            ticks={ticks}
            onTick={(v) => tick.mutate(v)}
            busy={tick.isPending}
          />
        </Section>
      )}

      <Section title={t('compliance.checks')}>
        <ItemList
          items={checks}
          ticks={ticks}
          onTick={(v) => tick.mutate(v)}
          busy={tick.isPending}
        />
      </Section>
    </div>
  );
}

function ItemList({
  items,
  ticks,
  onTick,
  busy,
}: {
  items: ComplianceItem[];
  ticks: ComplianceTicks;
  onTick: (v: { id: string; ticked: boolean; note?: string }) => void;
  busy: boolean;
}) {
  return (
    <ul className="flex flex-col divide-y divide-border">
      {items.map((i) => (
        <Item key={i.id} item={i} tick={ticks[i.id]} onTick={onTick} busy={busy} />
      ))}
    </ul>
  );
}

function Item({
  item,
  tick,
  onTick,
  busy,
}: {
  item: ComplianceItem;
  tick: ComplianceTicks[string] | undefined;
  onTick: (v: { id: string; ticked: boolean; note?: string }) => void;
  busy: boolean;
}) {
  const { t } = useTranslation();
  const [note, setNote] = useState(tick?.note ?? '');
  const ticked = Boolean(tick?.ticked);
  const cid = `tick-${item.id}`;
  return (
    <li
      data-testid={`compliance-item-${item.id}`}
      data-status={item.status}
      data-ticked={ticked}
      className={cn(
        'flex flex-col gap-2 py-3',
        item.needsHuman && !ticked && 'bg-warn-soft/40 -mx-2 px-2 rounded-lg',
      )}
    >
      <div className="flex flex-wrap items-start gap-2">
        <StatusMark status={item.status} />
        <div className="min-w-0 flex-1">
          <p className="text-sm font-medium" dir="auto">
            {named(item.check)}
          </p>
          {item.where && (
            <p className="text-xs text-muted" dir="auto">
              {t('compliance.where', { where: named(item.where) })}
            </p>
          )}
        </div>
      </div>
      {item.detail && item.detail !== item.check && (
        <p className="text-sm leading-relaxed" dir="auto">
          {named(item.detail)}
        </p>
      )}
      {item.fix && item.status !== 'pass' && (
        <p className="text-sm text-muted" dir="auto">
          <span className="font-medium">{t('compliance.fix')}: </span>
          {named(item.fix)}
        </p>
      )}
      {item.needsHuman && (
        <div className="flex flex-col gap-2 rounded-lg border border-border bg-surface p-3 sm:flex-row sm:items-center">
          <label htmlFor={cid} className="flex items-center gap-2 text-sm font-medium">
            <input
              id={cid}
              type="checkbox"
              data-testid={cid}
              checked={ticked}
              disabled={busy}
              onChange={(e) => onTick({ id: item.id, ticked: e.target.checked, note })}
              className="size-4 accent-[var(--accent)]"
            />
            {t('compliance.tick')}
          </label>
          <Input
            aria-label={t('compliance.noteLabel')}
            placeholder={t('compliance.notePh')}
            value={note}
            dir="auto"
            onChange={(e) => setNote(e.target.value)}
            onBlur={() =>
              ticked && note !== (tick?.note ?? '') && onTick({ id: item.id, ticked: true, note })
            }
            className="h-8 sm:flex-1"
          />
        </div>
      )}
    </li>
  );
}
