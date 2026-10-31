// A marketing term with a hover/focus explanation and a link to its Glossary entry.
import type { ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router-dom';
import type { TermId } from '../lib/glossary';
import { Tooltip } from './ui/tooltip';

export function Term({ id, children }: { id: TermId; children?: ReactNode }) {
  const { t } = useTranslation();
  return (
    <Tooltip
      content={
        <span className="flex flex-col gap-1">
          <span className="font-semibold">{t(`glossary.terms.${id}.title`)}</span>
          <span>{t(`glossary.terms.${id}.short`)}</span>
        </span>
      }
    >
      <Link
        to={`/glossary#${id}`}
        data-testid={`term-${id}`}
        className="cursor-help underline decoration-muted decoration-dotted underline-offset-4 hover:decoration-accent"
      >
        {children ?? t(`glossary.terms.${id}.title`)}
      </Link>
    </Tooltip>
  );
}
