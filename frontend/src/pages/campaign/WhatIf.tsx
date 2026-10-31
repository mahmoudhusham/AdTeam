// What-if sliders: budget, flight length and the channel split. Each change re-runs the Monte
// Carlo on the server (numpy only, no AI call) and nothing is saved.
import { useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Section } from '../../components/Section';
import { SimBadge } from '../../components/Sim';
import { Button } from '../../components/ui/button';
import { plainT } from '../../i18n';
import { api } from '../../lib/api';
import { fmtMoney, percent, platformName } from '../../lib/format';
import { rebalance } from '../../lib/workspace';
import type { SimSummary } from '../../lib/types';
import en from '../../locales/en.json';

export function WhatIf({
  campaignId,
  base,
  onResult,
}: {
  campaignId: string;
  base: SimSummary;
  onResult: (sim: SimSummary | null) => void;
}) {
  const { t } = useTranslation();
  const cur = base.meta.currency;
  const baseShares = base.meta.shares ?? {};
  const baseBudget = base.meta.budget ?? 0;
  const [shares, setShares] = useState(baseShares);
  const [budget, setBudget] = useState(baseBudget);
  const [days, setDays] = useState(base.meta.days);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(false);
  const touched = useRef(false);
  const seq = useRef(0);

  const dirty =
    budget !== baseBudget ||
    days !== base.meta.days ||
    Object.keys(baseShares).some((k) => Math.abs((shares[k] ?? 0) - baseShares[k]) > 0.005);

  useEffect(() => {
    if (!touched.current) return;
    if (!dirty) {
      onResult(null);
      return;
    }
    const mine = ++seq.current;
    const timer = setTimeout(() => {
      setBusy(true);
      api
        .whatIf(campaignId, { shares, budget, days })
        .then((r) => {
          if (mine !== seq.current) return;
          setError(false);
          onResult(r);
        })
        .catch(() => mine === seq.current && setError(true))
        .finally(() => mine === seq.current && setBusy(false));
    }, 120);
    return () => clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [shares, budget, days]);

  const change = (fn: () => void) => {
    touched.current = true;
    fn();
  };
  const reset = () => {
    touched.current = false;
    seq.current++;
    setShares(baseShares);
    setBudget(baseBudget);
    setDays(base.meta.days);
    setError(false);
    onResult(null);
  };
  const ids = Object.keys(baseShares);
  const step = Math.max(10 ** Math.floor(Math.log10(Math.max(baseBudget, 100))) / 10, 10);

  return (
    <Section
      title={t('results.whatIfTitle')}
      aside={<SimBadge />}
      testId="what-if"
    >
      <p className="mb-4 text-sm text-muted">{t('results.whatIfIntro')}</p>
      <div className="grid gap-5 md:grid-cols-2">
        <div className="flex flex-col gap-4">
          <label className="flex flex-col gap-1 text-sm font-medium">
            <span className="flex justify-between">
              {t('results.whatIfBudget')}
              <span className="tabular-nums" data-testid="whatif-budget-value">
                {fmtMoney(budget, cur)}
              </span>
            </span>
            <input
              type="range"
              data-testid="whatif-budget"
              className="w-full accent-[var(--accent)]"
              min={0}
              max={Math.max(baseBudget * 3, step * 10)}
              step={step}
              value={budget}
              onChange={(e) => change(() => setBudget(Number(e.target.value)))}
            />
          </label>
          <label className="flex flex-col gap-1 text-sm font-medium">
            <span className="flex justify-between">
              {t('results.whatIfDays')}
              <span className="tabular-nums" data-testid="whatif-days-value">
                {days}
              </span>
            </span>
            <input
              type="range"
              data-testid="whatif-days"
              className="w-full accent-[var(--accent)]"
              min={7}
              max={Math.max(base.meta.days * 3, 30)}
              step={1}
              value={days}
              onChange={(e) => change(() => setDays(Number(e.target.value)))}
            />
          </label>
        </div>
        <div className="flex flex-col gap-4">
          {ids.map((id) => (
            <label key={id} className="flex flex-col gap-1 text-sm font-medium">
              <span className="flex justify-between">
                {platformName(plainT, id, en.platforms)}
                <span className="tabular-nums" data-testid={`whatif-share-value-${id}`}>
                  {percent(shares[id] ?? 0)}
                </span>
              </span>
              <input
                type="range"
                data-testid={`whatif-share-${id}`}
                aria-label={t('results.whatIfShare', {
                  platform: platformName(plainT, id, en.platforms),
                  pct: percent(shares[id] ?? 0),
                })}
                className="w-full accent-[var(--accent)]"
                min={0}
                max={100}
                step={1}
                value={Math.round((shares[id] ?? 0) * 100)}
                onChange={(e) =>
                  change(() => setShares(rebalance(shares, id, Number(e.target.value) / 100)))
                }
              />
            </label>
          ))}
        </div>
      </div>
      <div className="mt-4 flex flex-wrap items-center gap-3 text-sm" aria-live="polite">
        <Button variant="secondary" size="sm" onClick={reset} disabled={!dirty}>
          {t('results.whatIfReset')}
        </Button>
        {busy && <span className="text-muted">{t('results.whatIfUpdating')}</span>}
        {error && <span className="text-danger">{t('results.whatIfError')}</span>}
        {dirty && !busy && !error && (
          <span className="text-muted" data-testid="whatif-active">
            {t('results.whatIfActive')}
          </span>
        )}
      </div>
    </Section>
  );
}
