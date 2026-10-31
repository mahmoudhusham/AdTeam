import { useId, useState, type KeyboardEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { addChip } from '../lib/wizard';
import { IconX } from './icons';

/** A list of short values: type and press Enter to add, × or Backspace to remove. */
export function ChipInput({
  field,
  label,
  values,
  onChange,
  placeholder,
  hint,
  suggestions,
}: {
  field: string;
  label: string;
  values: string[];
  onChange: (values: string[]) => void;
  placeholder?: string;
  hint?: string;
  suggestions?: string[];
}) {
  const { t } = useTranslation();
  const id = useId();
  const [draft, setDraft] = useState('');
  const commit = () => {
    const next = addChip(values, draft);
    if (next !== values) onChange(next);
    setDraft('');
  };
  const onKey = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'Enter' || e.key === ',') {
      e.preventDefault();
      commit();
    } else if (e.key === 'Backspace' && !draft && values.length) {
      onChange(values.slice(0, -1));
    }
  };
  return (
    <div className="flex flex-col gap-1.5" data-testid={`chips-${field}`}>
      <label htmlFor={id} className="text-sm font-medium text-text">
        {label}
      </label>
      <div className="flex min-h-10 flex-wrap items-center gap-1.5 rounded-lg border border-border-strong bg-surface px-2 py-1.5 focus-within:border-accent">
        {values.map((v) => (
          <span
            key={v}
            dir="auto"
            className="inline-flex items-center gap-1 rounded-full bg-accent-soft py-0.5 ps-2.5 pe-1 text-sm text-accent-ink"
          >
            {v}
            <button
              type="button"
              onClick={() => onChange(values.filter((x) => x !== v))}
              aria-label={t('common.remove', { item: v })}
              className="grid size-5 place-items-center rounded-full hover:bg-accent/15"
            >
              <IconX className="size-3" />
            </button>
          </span>
        ))}
        <input
          id={id}
          dir="auto"
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={onKey}
          onBlur={commit}
          placeholder={values.length ? '' : placeholder}
          list={suggestions ? `${id}-list` : undefined}
          aria-describedby={`${id}-hint`}
          className="h-7 min-w-32 flex-1 bg-transparent px-1 text-sm text-text outline-none placeholder:text-muted/80 focus-visible:outline-none"
        />
        {suggestions && (
          <datalist id={`${id}-list`}>
            {suggestions.map((s) => (
              <option key={s} value={s} />
            ))}
          </datalist>
        )}
      </div>
      <p id={`${id}-hint`} className="text-xs text-muted">
        {hint ? `${hint} ` : ''}
        {t('wizard.chipHint')}
      </p>
    </div>
  );
}
