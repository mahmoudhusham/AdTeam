import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from 'react';
import { useLocation } from 'react-router-dom';
import { cn } from '../../lib/utils';

type ToastTone = 'ok' | 'danger' | 'info';
interface ToastItem {
  id: number;
  text: string;
  tone: ToastTone;
}

const TOAST_MS = 4000;
const Ctx = createContext<(text: string, tone?: ToastTone) => void>(() => {});

/** Must sit inside the router: toasts are cleared when the route changes. */
export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([]);
  const next = useRef(1);
  const { pathname } = useLocation();

  useEffect(() => {
    // A new screen: old messages no longer apply.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setItems([]);
  }, [pathname]);

  const push = useCallback((text: string, tone: ToastTone = 'info') => {
    const id = next.current++;
    setItems((xs) => [...xs.filter((x) => x.text !== text).slice(-2), { id, text, tone }]);
    window.setTimeout(() => setItems((xs) => xs.filter((x) => x.id !== id)), TOAST_MS);
  }, []);
  const value = useMemo(() => push, [push]);
  return (
    <Ctx.Provider value={value}>
      {children}
      <div
        aria-live="polite"
        data-testid="toasts"
        className="pointer-events-none fixed end-4 bottom-4 z-50 flex w-[min(24rem,calc(100vw-2rem))] flex-col items-end gap-2"
      >
        {items.map((x) => (
          <div
            key={x.id}
            role={x.tone === 'danger' ? 'alert' : 'status'}
            className={cn(
              'pointer-events-auto w-full rounded-xl border px-4 py-3 text-sm shadow-lg',
              x.tone === 'danger'
                ? 'border-danger/30 bg-danger-soft text-danger'
                : x.tone === 'ok'
                  ? 'border-ok/30 bg-ok-soft text-ok'
                  : 'border-border bg-surface text-text',
            )}
          >
            {x.text}
          </div>
        ))}
      </div>
    </Ctx.Provider>
  );
}

// eslint-disable-next-line react-refresh/only-export-components
export function useToast() {
  return useContext(Ctx);
}
