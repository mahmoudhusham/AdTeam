import { useTranslation } from 'react-i18next';

export function UnauthorizedPage() {
  const { t } = useTranslation();
  return (
    <main
      data-testid="unauthorized"
      className="mx-auto flex min-h-screen max-w-lg flex-col items-center justify-center gap-4 px-6 text-center"
    >
      <div className="grid size-14 place-items-center rounded-full bg-accent-soft text-accent-ink">
        <svg
          viewBox="0 0 24 24"
          className="size-7"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.8"
          aria-hidden="true"
        >
          <rect x="5" y="10" width="14" height="10" rx="2" />
          <path d="M8 10V7a4 4 0 018 0v3" />
        </svg>
      </div>
      <h1 className="text-2xl font-semibold text-text">{t('errors.unauthorizedTitle')}</h1>
      <p className="leading-relaxed text-muted">{t('errors.unauthorizedBody')}</p>
    </main>
  );
}
