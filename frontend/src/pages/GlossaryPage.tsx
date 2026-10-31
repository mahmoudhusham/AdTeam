import { useEffect } from 'react';
import { useTranslation } from 'react-i18next';
import { useLocation } from 'react-router-dom';
import { GLOSSARY_TERMS } from '../lib/glossary';
import { Card } from '../components/ui/card';

export function GlossaryPage() {
  const { t } = useTranslation();
  const { hash } = useLocation();

  useEffect(() => {
    if (!hash) return;
    const el = document.getElementById(hash.slice(1));
    if (el) {
      el.scrollIntoView({ block: 'start' });
      el.focus({ preventScroll: true });
    }
  }, [hash]);

  return (
    <div className="grid gap-8 lg:grid-cols-[13rem_1fr]">
      <nav aria-label={t('glossary.onThisPage')} className="hidden lg:block">
        <div className="sticky top-24 flex flex-col gap-1">
          <p className="mb-1 text-xs font-semibold tracking-wide text-muted uppercase">
            {t('glossary.onThisPage')}
          </p>
          <a
            href="#simulation"
            className="rounded-md px-2 py-1 text-sm text-muted hover:bg-surface-2 hover:text-text"
          >
            {t('sim.howSure')}
          </a>
          {GLOSSARY_TERMS.map((id) => (
            <a
              key={id}
              href={`#${id}`}
              className="rounded-md px-2 py-1 text-sm text-muted hover:bg-surface-2 hover:text-text"
            >
              {t(`glossary.terms.${id}.title`)}
            </a>
          ))}
        </div>
      </nav>
      <div className="flex min-w-0 flex-col gap-6">
        <header>
          <h1 className="text-2xl font-semibold">{t('glossary.title')}</h1>
          <p className="mt-1 text-muted">{t('glossary.intro')}</p>
        </header>

        <Card id="simulation" tabIndex={-1} className="scroll-mt-24 border-accent/40 p-6">
          <h2 className="text-lg font-semibold">{t('glossary.terms.simulation.title')}</h2>
          <div className="mt-3 flex max-w-prose flex-col gap-3 leading-relaxed text-text">
            <p>{t('glossary.terms.simulation.body')}</p>
            <p>{t('glossary.terms.simulation.body2')}</p>
            <p>{t('glossary.terms.simulation.body3')}</p>
          </div>
        </Card>

        <dl className="flex flex-col gap-4">
          {GLOSSARY_TERMS.map((id) => (
            <Card key={id} id={id} tabIndex={-1} className="scroll-mt-24 p-5">
              <dt className="text-base font-semibold">{t(`glossary.terms.${id}.title`)}</dt>
              <dd className="mt-1 flex max-w-prose flex-col gap-2">
                <p className="font-medium text-text">{t(`glossary.terms.${id}.short`)}</p>
                <p className="leading-relaxed text-muted">{t(`glossary.terms.${id}.body`)}</p>
              </dd>
            </Card>
          ))}
        </dl>
      </div>
    </div>
  );
}
