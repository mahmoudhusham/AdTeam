// Help (§9.2.11): a guided tour of the first campaign, the FAQ, "What is a simulation and how
// much should I trust it?", and the user guide (docs/USER_GUIDE.md, shown in the app).
import { useQuery } from '@tanstack/react-query';
import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useLocation } from 'react-router-dom';
import { IconArrowLeft, IconArrowRight, IconBook } from '../components/icons';
import { SimBadge } from '../components/Sim';
import { Button } from '../components/ui/button';
import { Card } from '../components/ui/card';
import { Dialog } from '../components/ui/dialog';
import { ErrorMessage, Skeleton } from '../components/ui/misc';
import { api } from '../lib/api';
import { Markdown } from '../lib/markdown';
import { errorText } from '../lib/queries';

const TOUR = ['intro', 'wizard', 'team', 'needsYou', 'workspace', 'results', 'learn'] as const;
const TOUR_LINKS: Record<(typeof TOUR)[number], string> = {
  intro: '/',
  wizard: '/',
  team: '/',
  needsYou: '/',
  workspace: '/',
  results: '/help#simulation',
  learn: '/learnings',
};
const FAQ = [
  'offline',
  'time',
  'close',
  'cost',
  'trust',
  'people',
  'send',
  'arabic',
  'backup',
  'team',
] as const;

export function HelpPage() {
  const { t } = useTranslation();
  const { hash } = useLocation();
  const [tour, setTour] = useState(false);
  const guide = useQuery({ queryKey: ['guide'], queryFn: api.guide, staleTime: Infinity });

  useEffect(() => {
    if (!hash) return;
    const el = document.getElementById(hash.slice(1));
    el?.scrollIntoView({ block: 'start' });
  }, [hash, guide.data]);

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold">{t('help.title')}</h1>
          <p className="mt-1 max-w-prose text-muted">{t('help.intro')}</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button onClick={() => setTour(true)} data-testid="help-tour">
            {t('help.tour.start')}
          </Button>
          <Button variant="secondary" asChild>
            <Link to="/glossary">
              <IconBook className="size-4" /> {t('help.glossary')}
            </Link>
          </Button>
        </div>
      </div>
      <nav aria-label={t('help.onThisPage')} className="flex flex-wrap gap-2">
        {(['simulation', 'faq', 'guide'] as const).map((s) => (
          <a
            key={s}
            href={`#${s}`}
            className="rounded-full bg-surface-2 px-3 py-1 text-sm text-muted hover:text-text"
          >
            {t(`help.nav.${s}`)}
          </a>
        ))}
      </nav>

      <Card className="scroll-mt-20 p-6" id="simulation" data-testid="help-simulation">
        <div className="flex flex-wrap items-center gap-3">
          <h2 className="text-xl font-semibold">{t('help.sim.title')}</h2>
          <SimBadge />
        </div>
        <div className="mt-3 flex max-w-prose flex-col gap-3 leading-relaxed">
          {(['what', 'how', 'ranges', 'trust', 'notTrust', 'better'] as const).map((k) => (
            <div key={k}>
              <h3 className="font-semibold">{t(`help.sim.${k}Title`)}</h3>
              <p className="text-muted">{t(`help.sim.${k}`)}</p>
            </div>
          ))}
        </div>
      </Card>

      <Card className="scroll-mt-20 p-6" id="faq">
        <h2 className="text-xl font-semibold">{t('help.faqTitle')}</h2>
        <div className="mt-3 flex flex-col divide-y divide-border">
          {FAQ.map((k) => (
            <details key={k} className="group py-3" data-testid={`faq-${k}`}>
              <summary className="cursor-pointer font-medium marker:text-muted">
                {t(`help.faq.${k}.q`)}
              </summary>
              <p className="mt-2 max-w-prose leading-relaxed text-muted">{t(`help.faq.${k}.a`)}</p>
            </details>
          ))}
        </div>
      </Card>

      <Card className="scroll-mt-20 p-6" id="guide" data-testid="help-guide">
        {guide.isError ? (
          <ErrorMessage
            message={errorText(guide.error, t('help.guideMissing'))}
            onRetry={() => void guide.refetch()}
            retryLabel={t('common.retry')}
          />
        ) : !guide.data ? (
          <Skeleton className="h-60" />
        ) : (
          <div className="max-w-3xl">
            <Markdown source={guide.data} />
          </div>
        )}
      </Card>

      <TourDialog open={tour} onClose={() => setTour(false)} />
    </div>
  );
}

export function TourDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { t } = useTranslation();
  const [i, setI] = useState(0);
  const step = TOUR[i];
  const close = () => {
    setI(0);
    onClose();
  };
  return (
    <Dialog
      open={open}
      onOpenChange={(o) => !o && close()}
      title={t(`help.tour.${step}.title`)}
      description={t(`help.tour.${step}.body`)}
      testId="tour-dialog"
      footer={
        <>
          <span className="me-auto self-center text-xs text-muted" aria-live="polite">
            {t('help.tour.step', { n: i + 1, total: TOUR.length })}
          </span>
          <Button variant="ghost" disabled={i === 0} onClick={() => setI(i - 1)}>
            <IconArrowLeft /> {t('common.back')}
          </Button>
          {i < TOUR.length - 1 ? (
            <Button onClick={() => setI(i + 1)} data-testid="tour-next">
              {t('common.next')} <IconArrowRight />
            </Button>
          ) : (
            <Button asChild data-testid="tour-done">
              <Link to={TOUR_LINKS[step]} onClick={close}>
                {t('help.tour.done')}
              </Link>
            </Button>
          )}
        </>
      }
    >
      <p className="text-sm text-muted">{t(`help.tour.${step}.where`)}</p>
    </Dialog>
  );
}
