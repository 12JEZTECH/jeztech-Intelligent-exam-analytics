import React, { lazy, Suspense } from 'react';
import { createRoot } from 'react-dom/client';
import './style.css';

const App = lazy(() => import('./App'));

class AppErrorBoundary extends React.Component<React.PropsWithChildren, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  render() {
    if (this.state.failed) return <main role="alert" style={{padding:24}}><h2>Unable to load JEZTECH</h2><p>Please check your connection and try again.</p><button onClick={() => window.location.reload()}>Reload application</button></main>;
    return this.props.children;
  }
}

const root = document.getElementById('root');
if (root) createRoot(root).render(
  <React.StrictMode>
    <AppErrorBoundary>
      <Suspense fallback={<main role="status" aria-live="polite" style={{padding:24}}>Loading JEZTECH Exam Analytics…</main>}>
        <App />
      </Suspense>
    </AppErrorBoundary>
  </React.StrictMode>
);
