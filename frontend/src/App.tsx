import { useEffect, useState } from 'react';
import { Route, Routes } from 'react-router-dom';
import { ErrorBoundary } from './components/ErrorBoundary';
import { Layout } from './components/Layout';
import { UNAUTHORIZED_EVENT } from './lib/queries';
import { CampaignPage } from './pages/campaign/CampaignPage';
import { ComparePage } from './pages/ComparePage';
import { ComingLaterPage } from './pages/ComingLaterPage';
import { GlossaryPage } from './pages/GlossaryPage';
import { HomePage } from './pages/HomePage';
import { LearningsPage } from './pages/LearningsPage';
import { NotFoundPage } from './pages/NotFoundPage';
import { SetupPage } from './pages/SetupPage';
import { UnauthorizedPage } from './pages/UnauthorizedPage';
import { WizardPage } from './pages/wizard/WizardPage';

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
          <Route path="help" element={<ComingLaterPage page="help" />} />
          <Route path="settings" element={<ComingLaterPage page="settings" />} />
          <Route path="*" element={<NotFoundPage />} />
        </Route>
      </Routes>
    </ErrorBoundary>
  );
}
