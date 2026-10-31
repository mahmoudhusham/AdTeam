import { useTranslation } from 'react-i18next';
import { Link } from 'react-router-dom';
import { Button } from '../components/ui/button';

export function NotFoundPage() {
  const { t } = useTranslation();
  return (
    <div
      data-testid="not-found"
      className="mx-auto flex max-w-lg flex-col items-center gap-4 py-16 text-center"
    >
      <p className="text-5xl font-semibold text-accent" aria-hidden="true">
        404
      </p>
      <h1 className="text-2xl font-semibold">{t('errors.notFoundTitle')}</h1>
      <p className="leading-relaxed text-muted">{t('errors.notFoundBody')}</p>
      <Button asChild>
        <Link to="/">{t('common.backHome')}</Link>
      </Button>
    </div>
  );
}
