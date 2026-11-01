// A small, safe Markdown renderer for the in-app user guide (headings, paragraphs, lists,
// bold, inline code, links and pictures). Builds React elements; never injects HTML.
import type { ReactNode } from 'react';
import { token } from './api';

function inline(text: string, key: string): ReactNode[] {
  const out: ReactNode[] = [];
  const re = /(!\[([^\]]*)\]\(([^)]+)\))|(\[([^\]]+)\]\(([^)]+)\))|(\*\*([^*]+)\*\*)|(`([^`]+)`)/g;
  let last = 0;
  let m: RegExpExecArray | null;
  let i = 0;
  while ((m = re.exec(text))) {
    if (m.index > last) out.push(text.slice(last, m.index));
    const k = `${key}-${i++}`;
    if (m[1]) out.push(<GuideImage key={k} alt={m[2]} src={m[3]} />);
    else if (m[4]) {
      const href = m[6];
      const external = /^https?:/.test(href);
      out.push(
        <a
          key={k}
          href={href}
          className="font-medium text-accent-ink underline underline-offset-4"
          {...(external ? { target: '_blank', rel: 'noopener noreferrer' } : {})}
        >
          {m[5]}
        </a>,
      );
    } else if (m[7]) out.push(<strong key={k}>{m[8]}</strong>);
    else if (m[9])
      out.push(
        <code key={k} className="rounded bg-surface-2 px-1 py-0.5 text-[0.9em]">
          {m[10]}
        </code>,
      );
    last = re.lastIndex;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}

function GuideImage({ alt, src }: { alt: string; src: string }) {
  const name = src.split('/').pop() ?? '';
  return (
    <img
      alt={alt}
      loading="lazy"
      src={`/api/help/image/${encodeURIComponent(name)}?token=${encodeURIComponent(token)}`}
      className="my-3 block max-w-full rounded-lg border border-border"
    />
  );
}

function slug(text: string): string {
  return text
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-|-$/g, '');
}

export function Markdown({ source }: { source: string }) {
  const blocks: ReactNode[] = [];
  const lines = source.replace(/\r\n/g, '\n').split('\n');
  let para: string[] = [];
  let list: { ordered: boolean; items: string[] } | null = null;
  const flush = () => {
    const k = `b${blocks.length}`;
    if (para.length) {
      blocks.push(
        <p key={k} className="leading-relaxed">
          {inline(para.join(' '), k)}
        </p>,
      );
      para = [];
    }
    if (list) {
      const items = list.items.map((it, j) => <li key={j}>{inline(it, `${k}-${j}`)}</li>);
      blocks.push(
        list.ordered ? (
          <ol key={`${k}l`} className="list-decimal space-y-1 ps-6">
            {items}
          </ol>
        ) : (
          <ul key={`${k}l`} className="list-disc space-y-1 ps-6">
            {items}
          </ul>
        ),
      );
      list = null;
    }
  };
  for (const raw of lines) {
    const line = raw.trimEnd();
    const h = /^(#{1,4})\s+(.*)$/.exec(line);
    const li = /^\s*([-*]|\d+\.)\s+(.*)$/.exec(line);
    if (!line.trim()) flush();
    else if (h) {
      flush();
      const level = h[1].length;
      const cls = [
        'text-2xl font-semibold',
        'mt-4 text-xl font-semibold',
        'mt-2 text-lg font-semibold',
        'font-semibold',
      ][level - 1];
      const Tag = `h${Math.min(level + 1, 6)}` as 'h2';
      blocks.push(
        <Tag key={`h${blocks.length}`} id={slug(h[2])} className={cls}>
          {inline(h[2], `h${blocks.length}`)}
        </Tag>,
      );
    } else if (li) {
      if (para.length) flush();
      const ordered = /\d/.test(li[1]);
      if (list && list.ordered !== ordered) flush();
      list = list ?? { ordered, items: [] };
      list.items.push(li[2]);
    } else if (list && /^\s{2,}/.test(raw)) list.items[list.items.length - 1] += ` ${line.trim()}`;
    else {
      if (list) flush();
      para.push(line.trim());
    }
  }
  flush();
  return <div className="flex flex-col gap-3 text-text">{blocks}</div>;
}
