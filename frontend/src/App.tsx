import { lazy, Suspense, useEffect, useState } from 'react';
import { Skeleton } from './components/ui/misc';
import { Route, Routes } from 'react-router-dom';
import { ErrorBoundary } from './components/ErrorBoundary';
import { Layout } from './components/Layout';
import { UNAUTHORIZED_EVENT } from './lib/queries';
import { CampaignPage } from './pages/campaign/CampaignPage';
import { GlossaryPage } from './pages/GlossaryPage';
import { HomePage } from './pages/HomePage';
import { NotFoundPage } from './pages/NotFoundPage';
import { SetupPage } from './pages/SetupPage';
import { UnauthorizedPage } from './pages/UnauthorizedPage';
import { WizardPage } from './pages/wizard/WizardPage';

const ComparePage = lazy(() =>
  import('./pages/ComparePage').then((m) => ({ default: m.ComparePage })),
);
const HelpPage = lazy(() => import('./pages/HelpPage').then((m) => ({ default: m.HelpPage })));
const LearningsPage = lazy(() =>
  import('./pages/LearningsPage').then((m) => ({ default: m.LearningsPage })),
);
const SettingsPage = lazy(() =>
  import('./pages/SettingsPage').then((m) => ({ default: m.SettingsPage })),
);
const TrackerPage = lazy(() =>
  import('./pages/TrackerPage').then((m) => ({ default: m.TrackerPage })),
);

export default function App() {
  const [authLost, setAuthLost] = useState(false);
  useEffect(() => {
    const on = () => setAuthLost(true);
    window.addEventListener(UNAUTHORIZED_EVENT, on);
    return () => window.removeEventListener(UNAUTHORIZED_EVENT, on);
  }, []);

  if (authLost) return <UnauthorizedPage />;

  return (
    <ErrorBoundary>
      <Suspense fallback={<Skeleton className="m-8 h-64" />}>
        <Routes>
          <Route element={<Layout />}>
            <Route index element={<HomePage />} />
            <Route path="setup" element={<SetupPage />} />
            <Route path="new/:id" element={<WizardPage />} />
            <Route path="campaign/:id" element={<CampaignPage />} />
            <Route path="campaign/:id/:tab" element={<CampaignPage />} />
            <Route path="learnings" element={<LearningsPage />} />
            <Route path="compare" element={<ComparePage />} />
            <Route path="glossary" element={<GlossaryPage />} />
            <Route path="help" element={<HelpPage />} />
            <Route path="settings" element={<SettingsPage />} />
            <Route path="settings/tracker" element={<TrackerPage />} />
            <Route path="*" element={<NotFoundPage />} />
          </Route>
        </Routes>
      </Suspense>
    </ErrorBoundary>
  );
}
