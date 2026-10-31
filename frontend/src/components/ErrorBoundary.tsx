import { Component, type ReactNode } from 'react';
import i18n from '../i18n';
import { Button } from './ui/button';

/** Catches render crashes and shows a friendly message instead of a stack trace. */
export class ErrorBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  componentDidCatch(error: unknown) {
    console.error(error);
  }

  render() {
    if (!this.state.failed) return this.props.children;
    return (
      <main className="mx-auto flex min-h-screen max-w-lg flex-col items-center justify-center gap-4 px-6 text-center">
        <h1 className="text-xl font-semibold">{i18n.t('errors.crashTitle')}</h1>
        <p className="text-muted">{i18n.t('errors.crashBody')}</p>
        <Button onClick={() => window.location.reload()}>{i18n.t('errors.reload')}</Button>
      </main>
    );
  }
}
