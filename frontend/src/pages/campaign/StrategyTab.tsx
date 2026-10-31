// Brief & strategy: the approved brief, research, segments, messaging, strategy and the
// Critic's review rounds.
import type { ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { BulletList, Section } from '../../components/Section';
import { Badge } from '../../components/ui/badge';
import { EmptyState, Message } from '../../components/ui/misc';
import { percent } from '../../lib/format';
import type { Artifacts, Segment } from '../../lib/types';
import { asList, withPlatformNames } from '../../lib/workspace';
import en from '../../locales/en.json';

const named = (s: string) => withPlatformNames(s, en.platforms);

function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div>
      <dt className="text-sm font-medium text-muted">{label}</dt>
      <dd className="mt-0.5 text-sm leading-relaxed" dir="auto">
        {children}
      </dd>
    </div>
  );
}

function SubList({ title, items }: { title: string; items: string[] }) {
  if (!items.length) return null;
  return (
    <div>
      <h3 className="mb-1 text-sm font-semibold">{title}</h3>
      <BulletList items={items.map(named)} />
    </div>
  );
}

function Table({ head, rows }: { head: string[]; rows: ReactNode[][] }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[28rem] text-sm">
        <thead>
          <tr>
            {head.map((h) => (
              <th
                key={h}
                scope="col"
                className="py-2 pe-3 text-start text-xs font-medium text-muted"
              >
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i} className="border-t border-border align-top">
              {r.map((c, k) => (
                <td key={k} className="py-2 pe-3" dir="auto">
                  {c}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function StrategyTab({ arts }: { arts: Artifacts }) {
  const { t } = useTranslation();
  const { brief, research, messaging, strategy } = arts;
  const rounds = arts.reviews?.strategy ?? [];
  if (!brief && !research && !messaging && !strategy)
    return <EmptyState title={t('strategyTab.empty')} />;

  return (
    <div className="flex flex-col gap-6">
      {brief && (
        <Section title={t('strategyTab.brief')} testId="brief-section">
          <dl className="grid gap-4 md:grid-cols-2">
            <Field label={t('decision.objective')}>{brief.objective}</Field>
            <Field label={t('decision.audience')}>{brief.audience_summary}</Field>
            <Field label={t('decision.keyMessage')}>{brief.key_message}</Field>
            <Field label={t('decision.budgetNotes')}>{brief.budget_notes}</Field>
            <Field label={t('decision.timeline')}>{brief.timeline}</Field>
          </dl>
          {brief.kpis?.length > 0 && (
            <div className="mt-5">
              <h3 className="mb-1 text-sm font-semibold">{t('decision.kpis')}</h3>
              <Table
                head={[
                  t('strategyTab.kpiName'),
                  t('strategyTab.kpiTarget'),
                  t('strategyTab.kpiWhy'),
                ]}
                rows={brief.kpis.map((k) => [k.name, k.target, k.why])}
              />
            </div>
          )}
          <div className="mt-5 grid gap-5 md:grid-cols-2">
            <SubList title={t('decision.deliverables')} items={asList(brief.deliverables)} />
            <SubList title={t('strategyTab.constraints')} items={asList(brief.constraints)} />
            <SubList title={t('decision.openQuestions')} items={asList(brief.open_questions)} />
          </div>
          {asList(brief.assumptions).length > 0 && (
            <div className="mt-5 rounded-xl border border-warn/50 bg-warn-soft p-4">
              <h3 className="font-semibold text-warn">{t('strategyTab.assumed')}</h3>
              <ul className="mt-1 list-disc ps-5 text-sm text-text">
                {asList(brief.assumptions).map((a) => (
                  <li key={a} dir="auto">
                    {a}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </Section>
      )}

      {research && (
        <Section title={t('strategyTab.research')} testId="research-section">
          {research.sources_note && (
            <Message tone="info" className="mb-4" testId="sources-note">
              <span className="font-semibold">{t('strategyTab.sources')}: </span>
              {research.sources_note}
            </Message>
          )}
          <p className="text-sm leading-relaxed" dir="auto">
            {named(research.market_summary)}
          </p>
          <div className="mt-4 grid gap-5 md:grid-cols-3">
            <SubList title={t('strategyTab.insights')} items={asList(research.audience_insights)} />
            <SubList
              title={t('strategyTab.competitors')}
              items={asList(research.competitor_notes)}
            />
            <SubList title={t('strategyTab.trends')} items={asList(research.trends)} />
          </div>
        </Section>
      )}

      {research?.segments?.length ? (
        <section aria-labelledby="seg-h" data-testid="segments-section">
          <h2 id="seg-h" className="mb-3 text-lg font-semibold">
            {t('strategyTab.segments')}
          </h2>
          <ul className="grid gap-4 md:grid-cols-2">
            {research.segments.map((s, i) => (
              <li key={i}>
                <SegmentCard s={s} />
              </li>
            ))}
          </ul>
        </section>
      ) : null}

      {messaging && (
        <Section title={t('strategyTab.messaging')} testId="messaging-section">
          <Field label={t('strategyTab.positioning')}>{messaging.positioning}</Field>
          <div className="mt-4 grid gap-5 md:grid-cols-2">
            <SubList title={t('strategyTab.valueProps')} items={asList(messaging.value_props)} />
            <SubList title={t('strategyTab.taglines')} items={asList(messaging.tagline_options)} />
          </div>
          {messaging.proof_points?.length ? (
            <div className="mt-5">
              <h3 className="mb-1 text-sm font-semibold">{t('strategyTab.proof')}</h3>
              <ul className="flex flex-col gap-2 text-sm">
                {messaging.proof_points.map((p, i) => (
                  <li key={i} className="flex flex-wrap items-start gap-2" dir="auto">
                    <span className="min-w-0 flex-1">{p.claim}</span>
                    {/needs source/i.test(p.source ?? '') ? (
                      <Badge tone="warn">{t('strategyTab.needsSource')}</Badge>
                    ) : (
                      <span className="text-xs text-muted">
                        {t('strategyTab.from', { source: p.source })}
                      </span>
                    )}
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
          {messaging.objections?.length ? (
            <div className="mt-5">
              <h3 className="mb-1 text-sm font-semibold">{t('strategyTab.objections')}</h3>
              <dl className="flex flex-col gap-2 text-sm">
                {messaging.objections.map((o, i) => (
                  <div key={i}>
                    <dt className="font-medium" dir="auto">
                      “{o.objection}”
                    </dt>
                    <dd className="text-muted" dir="auto">
                      {o.response}
                    </dd>
                  </div>
                ))}
              </dl>
            </div>
          ) : null}
        </Section>
      )}

      {strategy && (
        <Section title={t('strategyTab.strategy')} testId="strategy-section">
          <dl className="grid gap-4 md:grid-cols-3">
            <Field label={t('overview.insight')}>{strategy.insight}</Field>
            <Field label={t('overview.platform')}>{strategy.creative_platform}</Field>
            <Field label={t('strategyTab.target')}>{strategy.target_segment}</Field>
          </dl>
          {strategy.funnel?.length ? (
            <div className="mt-5">
              <h3 className="mb-1 text-sm font-semibold">{t('strategyTab.funnel')}</h3>
              <Table
                head={[t('strategyTab.stage'), t('strategyTab.objective'), t('strategyTab.kpi')]}
                rows={strategy.funnel.map((f) => [
                  f.stage in en.strategyTab.stages
                    ? t(`strategyTab.stages.${f.stage as keyof typeof en.strategyTab.stages}`)
                    : f.stage,
                  f.objective,
                  f.kpi,
                ])}
              />
            </div>
          ) : null}
          {strategy.budget_logic?.length ? (
            <div className="mt-5">
              <h3 className="mb-1 text-sm font-semibold">{t('strategyTab.budgetLogic')}</h3>
              <p className="mb-2 text-xs text-muted">{t('strategyTab.budgetLogicHint')}</p>
              <Table
                head={[t('strategyTab.bucket'), t('strategyTab.share'), t('strategyTab.what')]}
                rows={strategy.budget_logic.map((b) => [
                  b.bucket in en.strategyTab.buckets
                    ? t(`strategyTab.buckets.${b.bucket as keyof typeof en.strategyTab.buckets}`)
                    : b.bucket,
                  percent(b.share),
                  named(b.what),
                ])}
              />
            </div>
          ) : null}
          <div className="mt-5 grid gap-5 md:grid-cols-3">
            <SubList title={t('strategyTab.kpiTree')} items={asList(strategy.kpi_tree)} />
            <SubList title={t('learnings.applied')} items={asList(strategy.learnings_applied)} />
            <SubList title={t('learnings.rejected')} items={asList(strategy.learnings_rejected)} />
          </div>
        </Section>
      )}

      {rounds.length > 0 && (
        <Section title={t('strategyTab.critic')} testId="critic-rounds">
          <ol className="flex flex-col gap-5">
            {rounds.map((r, i) => (
              <li key={i} className="flex flex-col gap-2">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-semibold">{t('strategyTab.round', { n: i + 1 })}</span>
                  <Badge tone={r.verdict === 'pass' ? 'ok' : 'warn'}>
                    {r.verdict === 'pass' ? t('strategyTab.pass') : t('strategyTab.revise')}
                  </Badge>
                </div>
                {r.summary && (
                  <p className="text-sm leading-relaxed" dir="auto">
                    {r.summary}
                  </p>
                )}
                <ul className="flex flex-col gap-2">
                  {(r.scores ?? []).map((s) => (
                    <li
                      key={s.criterion}
                      className="grid gap-1 text-sm sm:grid-cols-[12rem_8rem_1fr] sm:items-center"
                    >
                      <span className="font-medium" dir="auto">
                        {s.criterion}
                      </span>
                      <span className="flex items-center gap-2">
                        <span
                          className="flex gap-0.5"
                          role="img"
                          aria-label={t('strategyTab.scoreAria', { score: s.score })}
                        >
                          {[1, 2, 3, 4, 5].map((n) => (
                            <span
                              key={n}
                              className={`h-2 w-3 rounded-sm ${n <= s.score ? 'bg-accent' : 'bg-surface-2'}`}
                            />
                          ))}
                        </span>
                        <span className="text-xs text-muted tabular-nums">{s.score}/5</span>
                      </span>
                      <span className="text-muted" dir="auto">
                        {s.fix}
                      </span>
                    </li>
                  ))}
                </ul>
              </li>
            ))}
          </ol>
        </Section>
      )}
    </div>
  );
}

function SegmentCard({ s }: { s: Segment }) {
  const { t } = useTranslation();
  return (
    <div className="flex h-full flex-col gap-3 rounded-xl border border-border bg-surface p-5 shadow-card">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <h3 className="font-semibold" dir="auto">
          {s.name}
        </h3>
        {s.size_hint && (
          <Badge tone="neutral">{t('strategyTab.size', { size: s.size_hint })}</Badge>
        )}
      </div>
      <p className="text-sm leading-relaxed" dir="auto">
        {s.description}
      </p>
      <div className="grid gap-3 sm:grid-cols-2">
        <SubList title={t('strategyTab.motivations')} items={asList(s.motivations)} />
        <SubList title={t('strategyTab.barriers')} items={asList(s.barriers)} />
      </div>
      {asList(s.best_channels).length > 0 && (
        <p className="text-sm text-muted" dir="auto">
          <span className="font-medium">{t('strategyTab.channels')}: </span>
          {asList(s.best_channels).map(named).join(', ')}
        </p>
      )}
    </div>
  );
}
