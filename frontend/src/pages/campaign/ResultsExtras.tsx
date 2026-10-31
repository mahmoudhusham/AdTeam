// P4 sections of the Results tab: the mid-flight change, creators and press, and the ad ranking
// with the simulated audience.
import { useTranslation } from 'react-i18next';
import { Section } from '../../components/Section';
import { SimBadge } from '../../components/Sim';
import { plainT } from '../../i18n';
import { fmtMoney, fmtNum, platformName } from '../../lib/format';
import type { Range, SimSummary } from '../../lib/types';
import en from '../../locales/en.json';

function RangeLine({ label, r }: { label: string; r: Range }) {
  const { t } = useTranslation();
  return (
    <div className="flex flex-wrap items-baseline justify-between gap-2 text-sm">
      <span className="text-muted">{label}</span>
      <span className="tabular-nums">
        {t('sim.likely', { x: fmtNum(r.p50), low: fmtNum(r.p10), high: fmtNum(r.p90) })}
      </span>
    </div>
  );
}

export function OptimizationSection({
  opt,
  cur,
}: {
  opt: NonNullable<SimSummary['optimization']>;
  cur: string;
}) {
  const { t } = useTranslation();
  if (!opt.applied) {
    return (
      <Section title={t('results.optTitle')} aside={<SimBadge />} testId="optimization">
        <p className="text-sm text-muted">{opt.reason}</p>
      </Section>
    );
  }
  const mv = opt.decision.move;
  return (
    <Section title={t('results.optTitle')} aside={<SimBadge />} testId="optimization">
      <p className="mb-3 text-sm text-muted">{t('results.optIntro', { day: opt.day })}</p>
      <ul className="mb-4 list-disc ps-5 text-sm">
        {mv && (
          <li>
            {t('results.optMove', {
              amount: fmtMoney(mv.amount, cur),
              from: platformName(plainT, mv.from, en.platforms),
              to: platformName(plainT, mv.to, en.platforms),
            })}
          </li>
        )}
        {opt.decision.rotate.length > 0 && (
          <li>
            {t('results.optRotate', {
              platforms: opt.decision.rotate
                .map((p) => platformName(plainT, p, en.platforms))
                .join(', '),
            })}
          </li>
        )}
      </ul>
      <div className="flex flex-col gap-2">
        <RangeLine label={t('results.optWithout')} r={opt.without.conversions} />
        <RangeLine label={t('results.optWith')} r={opt.with.conversions} />
      </div>
      <p className="mt-3 text-xs text-muted">
        {t('results.optBetter', { pct: `${Math.round(opt.better_in * 100)}%` })}
      </p>
    </Section>
  );
}

export function EarnedSection({ sim, cur }: { sim: SimSummary; cur: string }) {
  const { t } = useTranslation();
  const er = sim.earned;
  if (!er) return null;
  return (
    <Section title={t('results.earnedTitle')} aside={<SimBadge />} testId="earned">
      <p className="mb-3 text-sm text-muted">{t('results.earnedIntro')}</p>
      <div className="grid gap-6 md:grid-cols-2">
        {er.creators && (
          <div className="flex flex-col gap-2">
            <h3 className="text-sm font-semibold">
              {t('results.creators', {
                count: er.creators.count,
                fees: fmtMoney(er.creators.fees, cur),
              })}
            </h3>
            <RangeLine label={t('results.creatorsReach')} r={er.creators.reach} />
            <RangeLine label={t('results.creatorsSales')} r={er.creators.conversions} />
          </div>
        )}
        <div className="flex flex-col gap-2">
          <h3 className="text-sm font-semibold">{t('results.organic')}</h3>
          <RangeLine label={t('results.organicReach')} r={er.organic.reach} />
          <p className="text-xs text-muted">
            {t('results.organicBreakout', {
              pct: `${(er.organic.breakout_chance * 100).toFixed(1)}%`,
            })}
          </p>
        </div>
      </div>
      {sim.all_in?.conversions && (
        <div className="mt-4 border-t border-border pt-3">
          <RangeLine label={t('results.allIn')} r={sim.all_in.conversions} />
        </div>
      )}
    </Section>
  );
}

export function CreativeSection({ creative }: { creative: NonNullable<SimSummary['creative']> }) {
  const { t } = useTranslation();
  const ranked = Object.entries(creative.ranking ?? {}).filter(([, r]) => r.texts?.length > 1);
  const pn = creative.panel;
  return (
    <Section title={t('results.creativeTitle')} aside={<SimBadge />} testId="creative">
      <p className="mb-3 text-sm text-muted">{t('results.creativeIntro')}</p>
      <div className="grid gap-6 md:grid-cols-2">
        <div className="flex flex-col gap-3">
          {ranked.map(([plat, r]) => (
            <div key={plat}>
              <h3 className="text-sm font-semibold">
                {t('results.rankedAds', { platform: platformName(plainT, plat, en.platforms) })}
              </h3>
              <ol className="ms-5 list-decimal text-sm" dir="auto">
                {r.order.map((i) => (
                  <li key={i}>{r.texts[i]}</li>
                ))}
              </ol>
            </div>
          ))}
        </div>
        {pn && (
          <div className="flex flex-col gap-2 text-sm">
            <p className="font-semibold">{t('results.intent', { x: pn.mean_intent.toFixed(1) })}</p>
            {pn.objections.length > 0 && (
              <>
                <h3 className="text-sm font-semibold">{t('results.objections')}</h3>
                <ul className="list-disc ps-5">
                  {pn.objections.map((o, i) => (
                    <li key={i} dir="auto">
                      <span className="text-muted">{o.segment}:</span> {o.reaction}
                    </li>
                  ))}
                </ul>
              </>
            )}
            <p className="text-xs text-muted">{t('results.panelNote')}</p>
          </div>
        )}
      </div>
      <p className="mt-4 border-t border-border pt-3 text-sm" data-testid="ranker-validation">
        {creative.validation.plain}
      </p>
    </Section>
  );
}
