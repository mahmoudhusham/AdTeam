import { useTranslation } from 'react-i18next';
import { Section } from '../../components/Section';
import { Badge } from '../../components/ui/badge';
import { EmptyState, Message } from '../../components/ui/misc';
import type { Artifacts } from '../../lib/types';

/** Applied/rejected learnings may arrive as plain strings or small objects. */
function learningText(x: unknown): { text: string; why: string } {
  if (typeof x === 'string') return { text: x, why: '' };
  if (x && typeof x === 'object') {
    const o = x as Record<string, unknown>;
    const text = String(o.statement ?? o.learning ?? o.text ?? o.id ?? '');
    const why = String(o.why ?? o.reason ?? '');
    return { text, why };
  }
  return { text: String(x ?? ''), why: '' };
}

export function LearningsTab({ arts }: { arts: Artifacts }) {
  const { t } = useTranslation();
  const l = arts.learnings;
  const applied = (l?.applied ?? []).map(learningText).filter((x) => x.text);
  const rejected = (l?.rejected ?? []).map(learningText).filter((x) => x.text);
  const hyps = l?.hypotheses ?? [];

  const list = (xs: { text: string; why: string }[]) => (
    <ul className="flex flex-col gap-2 text-sm">
      {xs.map((x, i) => (
        <li key={i} dir="auto">
          <span className="font-medium">{x.text}</span>
          {x.why && <span className="block text-muted">{x.why}</span>}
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
          <Section title={t('learnings.applied')}>
            {applied.length ? (
              list(applied)
            ) : (
              <p className="text-sm text-muted">{t('overview.empty')}</p>
            )}
          </Section>
          <Section title={t('learnings.rejected')}>
            {rejected.length ? (
              list(rejected)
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
      </Section>
    </div>
  );
}
