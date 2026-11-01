import { useTranslation } from 'react-i18next';
import { Link, NavLink, Outlet } from 'react-router-dom';
import { cn } from '../lib/utils';
import { EngineLight } from './EngineLight';

function LogoMark() {
  return (
    <svg viewBox="0 0 32 32" className="size-8" aria-hidden="true">
      <rect width="32" height="32" rx="8" className="fill-accent" />
      <circle cx="12" cy="13" r="4" fill="#fff" />
      <circle cx="21" cy="13" r="4" fill="#fff" opacity=".7" />
      <path
        d="M6 25c1.5-4 4-6 6-6s4.5 2 6 6M15 25c1.5-4 4-6 6-6s4.5 2 6 6"
        stroke="#fff"
        strokeWidth="2"
        fill="none"
        strokeLinecap="round"
      />
    </svg>
  );
}

export function Layout() {
  const { t } = useTranslation();
  const nav = [
    { to: '/', label: t('nav.home'), end: true },
    { to: '/learnings', label: t('nav.learnings') },
    { to: '/compare', label: t('nav.compare') },
    { to: '/glossary', label: t('nav.glossary') },
    { to: '/help', label: t('nav.help') },
    { to: '/settings', label: t('nav.settings') },
  ];
  return (
    <div className="flex min-h-screen flex-col">
      <a
        href="#main"
        className="sr-only z-50 rounded-lg bg-accent px-3 py-2 text-accent-text focus:not-sr-only focus:fixed focus:start-3 focus:top-3"
      >
        {t('app.skipToContent')}
      </a>
      <header className="sticky top-0 z-30 border-b border-border bg-surface/95 backdrop-blur">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-6 gap-y-2 px-4 py-2.5 sm:px-6">
          <Link to="/" className="flex items-center gap-2.5" aria-label={t('app.homeLink')}>
            <LogoMark />
            <span className="flex flex-col leading-tight">
              <span className="text-base font-semibold text-text">{t('app.name')}</span>
              <span className="text-xs text-muted">{t('app.tagline')}</span>
            </span>
          </Link>
          <nav aria-label={t('nav.label')} className="flex flex-1 items-center gap-1">
            {nav.map((n) => (
              <NavLink
                key={n.to}
                to={n.to}
                end={n.end}
                className={({ isActive }) =>
                  cn(
                    'rounded-lg px-3 py-1.5 text-sm font-medium transition-colors',
                    isActive
                      ? 'bg-accent-soft text-accent-ink'
                      : 'text-muted hover:bg-surface-2 hover:text-text',
                  )
                }
              >
                {n.label}
              </NavLink>
            ))}
          </nav>
          <EngineLight compact />
        </div>
      </header>
      <main
        id="main"
        tabIndex={-1}
        className="mx-auto w-full max-w-6xl flex-1 px-4 py-6 outline-none sm:px-6 sm:py-8"
      >
        <Outlet />
      </main>
    </div>
  );
}
