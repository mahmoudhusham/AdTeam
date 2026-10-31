import { useTranslation } from 'react-i18next';
import { CopyButton } from '../../components/CopyButton';
import { EditableText } from '../../components/EditableText';
import { BulletList, Section } from '../../components/Section';
import { Button } from '../../components/ui/button';
import { EmptyState } from '../../components/ui/misc';
import { saveBlob } from '../../lib/api';
import type { Artifacts, CampaignDetail, PrKit } from '../../lib/types';
import { asList } from '../../lib/workspace';

function prText(pr: PrKit, labels: { angle: string; targets: string; points: string }): string {
  return [
    pr.headline,
    '',
    pr.press_release,
    '',
    `${labels.angle}: ${pr.story_angle}`,
    '',
    `${labels.points}:`,
    ...asList(pr.talking_points).map((x) => `- ${x}`),
    '',
    `${labels.targets}:`,
    ...asList(pr.media_targets).map((x) => `- ${x}`),
  ].join('\n');
}

export function PrTab({ campaign, arts }: { campaign: CampaignDetail; arts: Artifacts }) {
  const { t } = useTranslation();
  const pr = arts.pr_kit;
  if (!pr) return <EmptyState title={t('pr.empty')} />;
  const labels = { angle: t('pr.angle'), targets: t('pr.targets'), points: t('pr.points') };
  const slug = (campaign.name || 'campaign')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-|-$/g, '');
  return (
    <div className="grid gap-6 lg:grid-cols-[1fr_20rem]">
      <div className="flex min-w-0 flex-col gap-6">
        <Section
          title={t('pr.releaseTitle')}
          aside={
            <div className="flex flex-wrap gap-2">
              <CopyButton testId="copy-pr" text={() => prText(pr, labels)} />
              <Button
                variant="secondary"
                size="sm"
                data-testid="export-pr-text"
                onClick={() =>
                  saveBlob(
                    new Blob([prText(pr, labels)], { type: 'text/plain;charset=utf-8' }),
                    `${slug}-press-release.txt`,
                  )
                }
              >
                {t('pr.exportText')}
              </Button>
            </div>
          }
        >
          <div className="flex flex-col gap-5">
            <EditableText
              campaignId={campaign.id}
              textKey="pr_kit.story_angle"
              value={pr.story_angle}
              label={t('pr.angle')}
              multiline
              rows={3}
            />
            <EditableText
              campaignId={campaign.id}
              textKey="pr_kit.headline"
              value={pr.headline}
              label={t('pr.headline')}
            />
            <div data-testid="pr-release">
              <EditableText
                campaignId={campaign.id}
                textKey="pr_kit.press_release"
                value={pr.press_release}
                label={t('pr.release')}
                multiline
                rows={14}
              />
            </div>
          </div>
        </Section>
      </div>
      <div className="flex flex-col gap-6">
        <Section title={t('pr.points')}>
          <BulletList items={asList(pr.talking_points)} empty={t('overview.empty')} />
        </Section>
        <Section title={t('pr.targets')}>
          <BulletList items={asList(pr.media_targets)} empty={t('overview.empty')} />
          <p className="mt-3 text-xs text-muted">{t('pr.targetsNote')}</p>
        </Section>
        {pr.rationale && (
          <Section title={t('pr.why')}>
            <p className="text-sm leading-relaxed text-muted" dir="auto">
              {pr.rationale}
            </p>
          </Section>
        )}
      </div>
    </div>
  );
}
