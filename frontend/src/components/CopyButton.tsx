import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { IconCheck } from './icons';
import { Button, type ButtonProps } from './ui/button';
import { useToast } from './ui/toast';

/** Copies text to the clipboard and says so. */
export function CopyButton({
  text,
  label,
  testId,
  ...props
}: { text: string | (() => string); label?: string; testId?: string } & Omit<
  ButtonProps,
  'onClick'
>) {
  const { t } = useTranslation();
  const toast = useToast();
  const [done, setDone] = useState(false);
  const copy = async () => {
    const value = typeof text === 'function' ? text() : text;
    try {
      await navigator.clipboard.writeText(value);
    } catch {
      // Fallback for windows without clipboard permission.
      const ta = document.createElement('textarea');
      ta.value = value;
      ta.style.position = 'fixed';
      ta.style.opacity = '0';
      document.body.appendChild(ta);
      ta.select();
      const ok = document.execCommand('copy');
      ta.remove();
      if (!ok) {
        toast(t('copy.failed'), 'danger');
        return;
      }
    }
    setDone(true);
    toast(t('copy.done'), 'ok');
    window.setTimeout(() => setDone(false), 2000);
  };
  return (
    <Button
      variant="secondary"
      size="sm"
      data-testid={testId}
      onClick={() => void copy()}
      {...props}
    >
      {done && <IconCheck className="size-4" />}
      {done ? t('copy.copied') : (label ?? t('copy.copy'))}
    </Button>
  );
}
