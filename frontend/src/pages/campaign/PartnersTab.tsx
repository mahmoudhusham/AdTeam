import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { CopyButton } from '../../components/CopyButton';
import { EditableText } from '../../components/EditableText';
import { Badge } from '../../components/ui/badge';
import { Card } from '../../components/ui/card';
import { EmptyState, Message } from '../../components/ui/misc';
import type { Artifacts, CampaignDetail, Partner } from '../../lib/types';
import { asList, isArchetype } from '../../lib/workspace';

export function PartnersTab({ campaign, arts }: { campaign: CampaignDetail; arts: Artifacts }) {
  const { t } = useTranslation();
  const partners = arts.partners?.partners ?? [];
  if (!partners.length) return <EmptyState title={t('partners.empty')} />;
  return (
    <div className="flex flex-col gap-6">
      <Message tone="info" testId="drafts-only">
        {t('partners.draftsOnly')}
      </Message>
      {arts.partners?.rationale && (
        <p className="text-sm text-muted" dir="auto">
          {arts.partners.rationale}
        </p>
      )}
      <ul className="grid gap-6 lg:grid-cols-2">
        {partners.map((p, i) => (
          <li key={i}>
            <PartnerCard campaignId={campaign.id} p={p} i={i} />
          </li>
        ))}
      </ul>
    </div>
  );
}

function VerifyBadge({ p }: { p: Partner }) {
  const { t } = useTranslation();
  if (isArchetype(p.name)) return <Badge tone="neutral">{t('partners.archetype')}</Badge>;
  if (p.verified)
    return (
      <Badge tone="ok">
        {t('partners.verified')}
        {p.source_url && (
          <a
            href={p.source_url}
            target="_blank"
            rel="noopener noreferrer"
            className="underline underline-offset-2"
          >
            {t('partners.source')}
          </a>
        )}
      </Badge>
    );
  return <Badge tone="warn">{t('partners.unverified')}</Badge>;
}

function PartnerCard({ campaignId, p, i }: { campaignId: string; p: Partner; i: number }) {
  const { t } = useTranslation();
  const vetting = asList(p.vetting);
  const [checked, setChecked] = useState<Record<number, boolean>>({});
  return (
    <Card data-testid={`partner-${i}`} className="flex h-full flex-col gap-4 p-5">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <h2 className="text-base font-semibold" dir="auto">
            {p.name}
          </h2>
          <p className="text-sm text-muted">{[p.kind, p.tier].filter(Boolean).join(' · ')}</p>
        </div>
        <VerifyBadge p={p} />
      </div>
      <dl className="grid gap-3 text-sm sm:grid-cols-2">
        {p.audience && (
          <div>
            <dt className="font-medium text-muted">{t('partners.audience')}</dt>
            <dd dir="auto">{p.audience}</dd>
          </div>
        )}
        {p.fee_range && (
          <div>
            <dt className="font-medium text-muted">{t('partners.fee')}</dt>
            <dd dir="auto">{p.fee_range}</dd>
          </div>
        )}
        {p.fit_reason && (
          <div className="sm:col-span-2">
            <dt className="font-medium text-muted">{t('partners.fit')}</dt>
            <dd dir="auto">{p.fit_reason}</dd>
          </div>
        )}
      </dl>
      {vetting.length > 0 && (
        <fieldset>
          <legend className="text-sm font-semibold">{t('partners.vetting')}</legend>
          <p className="text-xs text-muted">{t('partners.vettingHint')}</p>
          <ul className="mt-2 flex flex-col gap-1.5">
            {vetting.map((v, k) => (
              <li key={k}>
                <label className="flex items-start gap-2 text-sm">
                  <input
                    type="checkbox"
                    className="mt-0.5 size-4 accent-[var(--accent)]"
                    checked={Boolean(checked[k])}
                    onChange={(e) => setChecked((c) => ({ ...c, [k]: e.target.checked }))}
                  />
                  <span dir="auto">{v}</span>
                </label>
              </li>
            ))}
          </ul>
        </fieldset>
      )}
      <div className="rounded-xl border border-border bg-surface-2 p-4">
        <EditableText
          campaignId={campaignId}
          textKey={`partners.${i}.outreach_draft`}
          value={p.outreach_draft ?? ''}
          label={t('partners.outreach')}
          multiline
          rows={8}
        />
        <div className="mt-3 flex flex-wrap items-center gap-2">
          <CopyButton testId={`copy-outreach-${i}`} text={p.outreach_draft ?? ''} />
          <span className="text-xs text-muted">{t('partners.draftNote')}</span>
        </div>
      </div>
    </Card>
  );
}
