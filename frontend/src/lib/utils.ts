export type ClassValue = string | false | null | undefined | 0;

/** Join class names, skipping falsy values. */
export function cn(...parts: ClassValue[]): string {
  return parts.filter(Boolean).join(' ');
}

/** Drafts open in the wizard; everything else opens the campaign page. */
export function campaignLink(c: { id: string; status: string }): string {
  return c.status === 'draft' ? `/new/${c.id}` : `/campaign/${c.id}`;
}

/** Turn a model name like "qwen3:4b" into a testid-safe "qwen3-4b". */
export function safeId(s: string): string {
  return s.replace(/[:.]/g, '-');
}
