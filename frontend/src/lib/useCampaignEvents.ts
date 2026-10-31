// Live progress for one campaign: initial activity + Server-Sent Events.
import { useQueryClient } from '@tanstack/react-query';
import { useEffect, useRef, useState } from 'react';
import { api, eventSource } from './api';
import { keys } from './queries';
import type { ProgressEvent } from './types';

export interface CampaignEvents {
  /** Plain-language feed events (no streaming chunks), oldest first. */
  feed: ProgressEvent[];
  /** Every event seen, used to derive agent states (includes streaming chunks' status). */
  all: ProgressEvent[];
  /** Latest streaming text per agent. */
  streams: Record<string, string>;
  loaded: boolean;
  failed: boolean;
}

const MAX = 400;

export function useCampaignEvents(id: string, live: boolean): CampaignEvents {
  const qc = useQueryClient();
  const [state, setState] = useState<CampaignEvents>({
    feed: [],
    all: [],
    streams: {},
    loaded: false,
    failed: false,
  });
  const seen = useRef(new Set<number>());
  const refresh = useRef<number | undefined>(undefined);

  useEffect(() => {
    let cancelled = false;
    let es: EventSource | null = null;
    seen.current = new Set();
    // Reset when switching campaigns: this effect owns the subscription.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setState({ feed: [], all: [], streams: {}, loaded: false, failed: false });

    const scheduleRefresh = () => {
      window.clearTimeout(refresh.current);
      refresh.current = window.setTimeout(() => {
        void qc.invalidateQueries({ queryKey: keys.campaign(id) });
      }, 400);
    };

    const ingest = (e: ProgressEvent) => {
      if (seen.current.has(e.id)) return;
      seen.current.add(e.id);
      setState((s) => {
        const all = [...s.all, e].slice(-MAX);
        if (e.partial_text) {
          return { ...s, all, streams: { ...s.streams, [e.agent]: e.partial_text } };
        }
        return { ...s, all, feed: [...s.feed, e].slice(-MAX) };
      });
      if (!e.partial_text) scheduleRefresh();
      if (e.status === 'done' && (e.progress ?? 0) >= 0.999) {
        void qc.invalidateQueries({ queryKey: keys.artifacts(id) });
      }
    };

    api
      .activity(id)
      .then((r) => {
        if (cancelled) return;
        for (const e of r.events) seen.current.add(e.id);
        setState((s) => ({ ...s, feed: r.events, all: r.events, loaded: true }));
        if (!live) return;
        es = eventSource(`/api/campaigns/${id}/events?after=${r.last_id}`);
        es.addEventListener('progress', (m) => {
          try {
            ingest(JSON.parse((m as MessageEvent<string>).data) as ProgressEvent);
          } catch {
            /* ignore malformed */
          }
        });
      })
      .catch(() => {
        if (!cancelled) setState((s) => ({ ...s, loaded: true, failed: true }));
      });

    return () => {
      cancelled = true;
      es?.close();
      window.clearTimeout(refresh.current);
    };
  }, [id, live, qc]);

  return state;
}
