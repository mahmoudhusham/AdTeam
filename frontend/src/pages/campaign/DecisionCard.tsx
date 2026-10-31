// "Needs you" decision cards: approve the brief, pick a concept.
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useState, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { IconAlert } from '../../components/icons';
import { Badge } from '../../components/ui/badge';
import { Button } from '../../components/ui/button';
import { Field, Input, Textarea } from '../../components/ui/input';
import { Message } from '../../components/ui/misc';
import { useToast } from '../../components/ui/toast';
import { api } from '../../lib/api';
import { errorText, keys } from '../../lib/queries';
import type { Brief, CampaignDetail, Concept, CriticNote, Decision } from '../../lib/types';
import { cn } from '../../lib/utils';
import { asList } from '../../lib/workspace';

function useAnswer(campaignId: string, decisionId: string) {
  const qc = useQueryClient();
  const toast = useToast();
  const { t } = useTranslation();
  return useMutation({
    mutationFn: (answer: unknown) => api.answer(decisionId, answer),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: keys.campaign(campaignId) });
      void qc.invalidateQueries({ queryKey: keys.campaigns });
    },
    onError: (e) => {
      toast(errorText(e, t('decision.failed')), 'danger');
      void qc.invalidateQueries({ queryKey: keys.campaign(campaignId) });
    },
  });
}

function Shell({ title, intro, children }: { title: string; intro: string; children: ReactNode }) {
  const { t } = useTranslation();
  return (
    <section
      data-testid="decision-card"
      aria-labelledby="decision-h"
      className="rounded-2xl border-2 border-warn/60 bg-surface p-5 shadow-card sm:p-6"
    >
      <Badge tone="warn" className="mb-2">
        <IconAlert className="size-3.5" /> {t('decision.needsYou')}
      </Badge>
      <h2 id="decision-h" className="text-xl font-semibold">
        {title}
      </h2>
      <p className="mt-1 max-w-prose text-sm leading-relaxed text-muted">{intro}</p>
      <div className="mt-5">{children}</div>
    </section>
  );
}

export function DecisionCard({
  campaign,
  decision,
}: {
  campaign: CampaignDetail;
  decision: Decision;
}) {
  const { t } = useTranslation();
  if (decision.kind === 'approve_brief' && decision.payload.brief)
    return <BriefDecision key={decision.id} campaign={campaign} decision={decision} />;
  if (decision.kind === 'pick_concept' && decision.payload.concepts)
    return <ConceptDecision key={decision.id} campaign={campaign} decision={decision} />;
  return (
    <Shell title={t('decision.unknownTitle')} intro={t('decision.unknownBody')}>
      {null}
    </Shell>
  );
}

function BriefDecision({ campaign, decision }: { campaign: CampaignDetail; decision: Decision }) {
  const { t } = useTranslation();
  const original = decision.payload.brief as Brief;
  const [brief, setBrief] = useState<Brief>(original);
  const answer = useAnswer(campaign.id, decision.id);
  const set = (k: keyof Brief) => (e: { target: { value: string } }) =>
    setBrief((b) => ({ ...b, [k]: e.target.value }));

  const text = (
    k: 'objective' | 'audience_summary' | 'key_message' | 'budget_notes' | 'timeline',
    label: string,
    multi = false,
  ) => (
    <Field label={label}>
      {({ id }) =>
        multi ? (
          <Textarea
            id={id}
            data-testid={`brief-${k}`}
            dir="auto"
            rows={3}
            value={brief[k] ?? ''}
            onChange={set(k)}
          />
        ) : (
          <Input
            id={id}
            data-testid={`brief-${k}`}
            dir="auto"
            value={brief[k] ?? ''}
            onChange={set(k)}
          />
        )
      }
    </Field>
  );

  const kpis = Array.isArray(brief.kpis) ? brief.kpis : [];
  const assumptions = asList(brief.assumptions);
  const deliverables = asList(brief.deliverables);
  const questions = asList(brief.open_questions);

  return (
    <Shell title={t('decision.briefTitle')} intro={t('decision.briefIntro')}>
      <div className="flex flex-col gap-4">
        {text('objective', t('decision.objective'), true)}
        {text('audience_summary', t('decision.audience'), true)}
        {text('key_message', t('decision.keyMessage'), true)}
        <div className="grid gap-4 sm:grid-cols-2">
          {text('budget_notes', t('decision.budgetNotes'), true)}
          {text('timeline', t('decision.timeline'), true)}
        </div>

        {assumptions.length > 0 && (
          <div
            className="rounded-xl border border-warn/50 bg-warn-soft p-4"
            data-testid="brief-assumptions"
          >
            <h3 className="font-semibold text-warn">{t('decision.assumptions')}</h3>
            <p className="text-xs text-warn">{t('decision.assumptionsHint')}</p>
            <ul className="mt-2 list-disc ps-5 text-sm text-text">
              {assumptions.map((a) => (
                <li key={a} dir="auto">
                  {a}
                </li>
              ))}
            </ul>
          </div>
        )}

        <div className="grid gap-4 sm:grid-cols-2">
          {kpis.length > 0 && (
            <ReadList title={t('decision.kpis')}>
              {kpis.map((k) => (
                <li key={k.name} dir="auto">
                  <span className="font-medium">{k.name}</span>
                  {k.target && <>: {k.target}</>}
                  {k.why && <span className="block text-xs text-muted">{k.why}</span>}
                </li>
              ))}
            </ReadList>
          )}
          {deliverables.length > 0 && (
            <ReadList title={t('decision.deliverables')}>
              {deliverables.map((d) => (
                <li key={d} dir="auto">
                  {d}
                </li>
              ))}
            </ReadList>
          )}
          {questions.length > 0 && (
            <ReadList title={t('decision.openQuestions')}>
              {questions.map((d) => (
                <li key={d} dir="auto">
                  {d}
                </li>
              ))}
            </ReadList>
          )}
        </div>

        <Button
          size="lg"
          data-testid="approve-brief"
          className="self-start"
          disabled={answer.isPending}
          onClick={() => answer.mutate({ approved: true, brief })}
        >
          {answer.isPending ? t('decision.sending') : t('decision.approve')}
        </Button>
      </div>
    </Shell>
  );
}

function ReadList({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="rounded-xl border border-border bg-surface-2 p-4">
      <h3 className="text-sm font-semibold">{title}</h3>
      <ul className="mt-2 flex list-disc flex-col gap-1 ps-5 text-sm">{children}</ul>
    </div>
  );
}

function ConceptDecision({ campaign, decision }: { campaign: CampaignDetail; decision: Decision }) {
  const { t } = useTranslation();
  const payload = decision.payload.concepts as {
    concepts: Concept[];
    chosen_index: number;
    choice_reason: string;
    critic_notes?: CriticNote[];
  };
  const concepts = Array.isArray(payload.concepts) ? payload.concepts : [];
  const critic = Array.isArray(payload.critic_notes) ? payload.critic_notes : [];
  const answer = useAnswer(campaign.id, decision.id);
  const [round, setRound] = useState(false);
  const [feedback, setFeedback] = useState('');
  // `rounds_left` sits on the decision payload; 0 means no more concept rounds on this preset.
  const roundsLeft = decision.payload.rounds_left;
  const noRoundsLeft = typeof roundsLeft === 'number' && roundsLeft <= 0;

  return (
    <Shell title={t('decision.conceptTitle')} intro={t('decision.conceptIntro')}>
      <div className={cn('grid gap-4', concepts.length >= 3 ? 'lg:grid-cols-3' : 'md:grid-cols-2')}>
        {concepts.map((c, i) => {
          const rec = i === payload.chosen_index;
          return (
            <article
              key={i}
              data-testid={`concept-card-${i}`}
              className={cn(
                'flex flex-col gap-3 rounded-xl border p-4',
                rec ? 'border-accent bg-accent-soft/40' : 'border-border bg-surface',
              )}
            >
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-xs font-medium text-muted">
                  {t('decision.concept', { n: i + 1 })}
                </span>
                {rec && <Badge tone="accent">{t('decision.recommended')}</Badge>}
              </div>
              <h3 className="text-lg font-semibold" dir="auto">
                {c.title}
              </h3>
              <ConceptRow label={t('decision.idea')}>{c.idea}</ConceptRow>
              <ConceptRow label={t('decision.keyVisual')}>
                <span className="italic">{c.key_visual}</span>
              </ConceptRow>
              <ConceptRow label={t('decision.headline')}>
                <span className="font-medium">“{c.sample_headline}”</span>
              </ConceptRow>
              <ConceptRow label={t('decision.tone')}>{c.tone}</ConceptRow>
              <ConceptRow label={t('decision.why')}>{c.why_it_works}</ConceptRow>
              {rec && payload.choice_reason && (
                <div className="rounded-lg bg-surface p-3">
                  <p className="text-xs font-semibold text-muted">{t('decision.whyPick')}</p>
                  <p className="text-sm leading-relaxed" dir="auto">
                    {payload.choice_reason}
                  </p>
                </div>
              )}
              <CriticNotes note={critic.find((n) => n.concept_index === i)} index={i} />

              <Button
                data-testid={`pick-concept-${i}`}
                className="mt-auto"
                variant={rec ? 'primary' : 'secondary'}
                disabled={answer.isPending}
                onClick={() => answer.mutate({ chosen_index: i })}
              >
                {t('decision.pick')}
              </Button>
            </article>
          );
        })}
      </div>
      <div className="mt-5 flex flex-col gap-3">
        {noRoundsLeft ? (
          <div className="flex flex-col gap-1">
            <Button variant="secondary" data-testid="another-round" className="self-start" disabled>
              {t('decision.anotherRound')}
            </Button>
            <p className="text-sm text-muted" data-testid="no-rounds-left">
              {t('decision.noRoundsLeft')}
            </p>
          </div>
        ) : !round ? (
          <Button
            variant="secondary"
            data-testid="another-round"
            className="self-start"
            onClick={() => setRound(true)}
          >
            {t('decision.anotherRound')}
          </Button>
        ) : (
          <div className="flex flex-col gap-2 rounded-xl border border-border p-4">
            <Field label={t('decision.feedbackLabel')}>
              {({ id }) => (
                <Textarea
                  id={id}
                  data-testid="another-round-feedback"
                  dir="auto"
                  rows={3}
                  value={feedback}
                  onChange={(e) => setFeedback(e.target.value)}
                  placeholder={t('decision.feedbackPh')}
                  autoFocus
                />
              )}
            </Field>
            <div className="flex flex-wrap gap-2">
              <Button
                data-testid="another-round-submit"
                disabled={answer.isPending}
                onClick={() => answer.mutate({ another_round: true, feedback })}
              >
                {t('decision.sendFeedback')}
              </Button>
              <Button variant="secondary" onClick={() => setRound(false)}>
                {t('common.cancel')}
              </Button>
            </div>
          </div>
        )}
        {answer.isError && (
          <Message tone="danger">{errorText(answer.error, t('decision.failed'))}</Message>
        )}
      </div>
    </Shell>
  );
}

function CriticNotes({ note, index }: { note: CriticNote | undefined; index: number }) {
  const { t } = useTranslation();
  if (!note) return null;
  const strengths = asList(note.strengths);
  const concerns = asList(note.concerns);
  return (
    <div
      data-testid={`critic-notes-${index}`}
      className="rounded-lg border border-border bg-surface-2 p-3 text-sm"
    >
      <div className="flex items-center justify-between gap-2">
        <p className="text-xs font-semibold text-muted">{t('decision.criticNotes')}</p>
        <Badge tone="neutral">{t('decision.criticScore', { score: note.score })}</Badge>
      </div>
      {strengths.length > 0 && (
        <>
          <p className="mt-2 text-xs font-medium text-ok">{t('decision.strengths')}</p>
          <ul className="list-disc ps-5">
            {strengths.map((s) => (
              <li key={s} dir="auto">
                {s}
              </li>
            ))}
          </ul>
        </>
      )}
      {concerns.length > 0 && (
        <>
          <p className="mt-2 text-xs font-medium text-warn">{t('decision.concerns')}</p>
          <ul className="list-disc ps-5">
            {concerns.map((s) => (
              <li key={s} dir="auto">
                {s}
              </li>
            ))}
          </ul>
        </>
      )}
    </div>
  );
}

function ConceptRow({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div>
      <p className="text-xs font-medium tracking-wide text-muted uppercase">{label}</p>
      <p className="mt-0.5 text-sm leading-relaxed" dir="auto">
        {children}
      </p>
    </div>
  );
}
