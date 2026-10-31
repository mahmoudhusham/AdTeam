import { useMutation } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router-dom';
import { CopyButton } from '../../components/CopyButton';
import { Section } from '../../components/Section';
import { SimBadge } from '../../components/Sim';
import { Button } from '../../components/ui/button';
import { Message } from '../../components/ui/misc';
import { plainT } from '../../i18n';
import { ApiError, download } from '../../lib/api';
import { platformName } from '../../lib/format';
import { errorText } from '../../lib/queries';
import type { Artifacts, CampaignDetail } from '../../lib/types';
import { buildAllCopyText, complianceItems, pendingItems } from '../../lib/workspace';
import en from '../../locales/en.json';

export function ExportTab({ campaign, arts }: { campaign: CampaignDetail; arts: Artifacts }) {
  const { t } = useTranslation();
  const pending = pendingItems(complianceItems(arts.compliance), arts.compliance_ticks).length;
  const notDone = campaign.status !== 'done';
  const blocked = pending > 0 || notDone;
  const slug = (campaign.name || 'campaign')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-|-$/g, '');

  const explain = (e: unknown) =>
    e instanceof ApiError && e.status === 503
      ? t('export.pdfUnavailable', { detail: e.message })
      : errorText(e, t('export.failed'));

  const zip = useMutation({
    mutationFn: () =>
      download(`/api/campaigns/${campaign.id}/export/zip`, `${slug}-campaign-pack.zip`),
  });
  const pdf = useMutation({
    mutationFn: () => download(`/api/campaigns/${campaign.id}/export/pdf`, `${slug}-report.pdf`),
  });

  const allCopy = () =>
    buildAllCopyText(arts.copy, (id) => platformName(plainT, id, en.platforms), {
      version: (n) => t('ads.variant', { n }),
      hook: t('ads.hook'),
      headline: t('ads.headline'),
      text: t('ads.primaryText'),
      cta: t('ads.cta'),
      hashtags: t('ads.hashtags'),
    });

  return (
    <div className="flex flex-col gap-6">
      {blocked && (
        <Message
          tone="warn"
          testId="export-blocked"
          title={notDone ? t('export.notDone') : t('compliance.pending', { count: pending })}
          action={
            !notDone && (
              <Button variant="secondary" size="sm" asChild>
                <Link to={`/campaign/${campaign.id}/compliance`}>{t('export.openCompliance')}</Link>
              </Button>
            )
          }
        >
          {notDone ? null : t('export.blockedHint')}
        </Message>
      )}
      <div className="grid gap-6 md:grid-cols-3">
        <Section title={t('export.zipTitle')}>
          <p className="mb-4 text-sm leading-relaxed text-muted">{t('export.zipBody')}</p>
          <Button
            data-testid="export-zip"
            disabled={blocked || zip.isPending}
            onClick={() => zip.mutate()}
          >
            {zip.isPending ? t('export.preparing') : t('export.zip')}
          </Button>
          {zip.isError && (
            <Message tone="danger" className="mt-3">
              {explain(zip.error)}
            </Message>
          )}
        </Section>
        <Section title={t('export.pdfTitle')}>
          <p className="mb-4 text-sm leading-relaxed text-muted">{t('export.pdfBody')}</p>
          <Button
            data-testid="export-pdf"
            disabled={blocked || pdf.isPending}
            onClick={() => pdf.mutate()}
          >
            {pdf.isPending ? t('export.preparing') : t('export.pdf')}
          </Button>
          {pdf.isError && (
            <Message tone="danger" className="mt-3">
              {explain(pdf.error)}
            </Message>
          )}
        </Section>
        <Section title={t('export.copyTitle')}>
          <p className="mb-4 text-sm leading-relaxed text-muted">{t('export.copyBody')}</p>
          <CopyButton
            testId="copy-all-copy"
            variant="primary"
            size="md"
            text={allCopy}
            label={t('export.copyAll')}
            disabled={!arts.copy || Object.keys(arts.copy).length === 0}
          />
        </Section>
      </div>
      <p
        className="flex flex-wrap items-center gap-2 text-sm text-muted"
        data-testid="export-sim-note"
      >
        <SimBadge />
        {t('export.simNote')}
      </p>
    </div>
  );
}
