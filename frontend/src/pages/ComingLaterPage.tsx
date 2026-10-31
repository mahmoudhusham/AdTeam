import { useTranslation } from 'react-i18next';
import { Link } from 'react-router-dom';
import { IconClock } from '../components/icons';
import { Button } from '../components/ui/button';
import { EmptyState } from '../components/ui/misc';

export function ComingLaterPage({ page }: { page: 'help' | 'settings' }) {
  const { t } = useTranslation();
  return (
    <div className="flex flex-col gap-6">
      <h1 className="text-2xl font-semibold">{t(`later.${page}Title`)}</h1>
      <EmptyState
        icon={<IconClock className="size-8" />}
        title={t('later.title')}
        body={t(`later.${page}`)}
        action={
          <Button variant="secondary" asChild>
            <Link to="/glossary">{t('later.openGlossary')}</Link>
          </Button>
        }
      />
    </div>
  );
}
