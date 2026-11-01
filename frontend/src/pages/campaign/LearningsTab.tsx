import { useTranslation } from 'react-i18next';
import { Link } from 'react-router-dom';
import { Section } from '../../components/Section';
import { Badge } from '../../components/ui/badge';
import { EmptyState, Message } from '../../components/ui/misc';
import { learningRef, STATUS_TONE } from '../../lib/learning';
import type { Artifacts, LearningRef } from '../../lib/types';

export function LearningsTab({ arts }: { arts: Artifacts }) {
  const { t } = useTranslation();
  const l = arts.learnings;
  const applied = (l?.applied ?? []).map(learningRef).filter((x) => x.statement);
  const rejected = (l?.rejected ?? []).map(learningRef).filter((x) => x.statement);
  const hyps = l?.hypotheses ?? [];

  const list = (xs: LearningRef[], testId: string) => (
    <ul className="flex flex-col gap-3 text-sm" data-testid={testId}>
      {xs.map((x, i) => (
        <li key={i} dir="auto" className="flex flex-col gap-1">
          <span className="flex flex-wrap items-start gap-2">
            {x.status && <Badge tone={STATUS_TONE[x.status]}>{t(`library.status.${x.status}`)}</Badge>}
            <span className="min-w-0 flex-1 font-medium">{x.statement}</span>
          </span>
          {x.why && <span className="text-muted">{x.why}</span>}
        </li>
      ))}
    </ul>
  );

  return (
    <div className="flex flex-col gap-6">
      {applied.length === 0 && rejected.length === 0 ? (
        <EmptyState title={t('learnings.noneTitle')} body={t('learnings.noneBody')} />
      ) : (
        <div className="grid gap-6 lg:grid-cols-2">
          <Section title={t('learnings.applied')} testId="learnings-applied">
            {applied.length ? (
              list(applied, 'applied-list')
            ) : (
              <p className="text-sm text-muted">{t('overview.empty')}</p>
            )}
          </Section>
          <Section title={t('learnings.rejected')} testId="learnings-rejected">
            {rejected.length ? (
              list(rejected, 'rejected-list')
            ) : (
              <p className="text-sm text-muted">{t('overview.empty')}</p>
            )}
          </Section>
        </div>
      )}

      <Section title={t('learnings.hypotheses')} testId="learnings-hypotheses">
        <Message tone="info" className="mb-4">
          {t('learnings.hypothesesHint')}
        </Message>
        {hyps.length === 0 ? (
          <p className="text-sm text-muted">{t('learnings.noHypotheses')}</p>
        ) : (
          <ul className="flex flex-col gap-3">
            {hyps.map((h, i) => (
              <li key={i} className="flex flex-wrap items-start gap-2 text-sm">
                <Badge tone="warn">{t('learnings.hypothesisBadge')}</Badge>
                <span className="min-w-0 flex-1" dir="auto">
                  {h.statement}
                </span>
              </li>
            ))}
          </ul>
        )}
        <p className="mt-4 text-sm">
          <Link to="/learnings" className="font-medium text-accent-ink underline-offset-4 hover:underline">
            {t('learnings.openLibrary')}
          </Link>
        </p>
      </Section>
    </div>
  );
}
