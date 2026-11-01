// Settings (§9.2.10): speed, team, AI engines, spending limit, cloud keys, video, notifications,
// folders, backup and restore, model updates, experiment tracker and diagnostic info.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useRef, useState, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router-dom';
import { CloudKeys } from '../components/CloudKeys';
import { CopyButton } from '../components/CopyButton';
import { IconDownload, IconUpload } from '../components/icons';
import { PresetPicker } from '../components/PresetPicker';
import { Section } from '../components/Section';
import { Badge } from '../components/ui/badge';
import { Button } from '../components/ui/button';
import { Dialog } from '../components/ui/dialog';
import { Field, Input, Select } from '../components/ui/input';
import { ErrorMessage, Message, Skeleton } from '../components/ui/misc';
import { useToast } from '../components/ui/toast';
import { api, download } from '../lib/api';
import { errorText, keys, settingsKey, useSettings, useSystem } from '../lib/queries';
import type { CustomAgent, Settings, SystemInfo, TierSetting } from '../lib/types';
import { ModelRow } from './SetupPage';

const SECTIONS = [
  'speed',
  'team',
  'engines',
  'spending',
  'keys',
  'video',
  'notifications',
  'folders',
  'backup',
  'models',
  'support',
] as const;

function useSave() {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const toast = useToast();
  return useMutation({
    mutationFn: (body: Record<string, unknown>) => api.saveSettings(body),
    onSuccess: (s) => {
      qc.setQueryData(settingsKey, s);
      void qc.invalidateQueries({ queryKey: keys.system });
      void qc.invalidateQueries({ queryKey: ['team'] });
      toast(t('common.saved'), 'ok');
    },
    onError: (e) => toast(errorText(e, t('settings.saveFailed')), 'danger'),
  });
}

export function SettingsPage() {
  const { t } = useTranslation();
  const q = useSettings();
  const sys = useSystem();
  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-2xl font-semibold">{t('settings.title')}</h1>
        <p className="mt-1 max-w-prose text-muted">{t('settings.intro')}</p>
      </div>
      <nav aria-label={t('settings.jump')} className="flex flex-wrap gap-2">
        {SECTIONS.map((s) => (
          <a
            key={s}
            href={`#settings-${s}`}
            className="rounded-full bg-surface-2 px-3 py-1 text-sm text-muted hover:text-text"
          >
            {t(`settings.${s}.title`)}
          </a>
        ))}
      </nav>
      {q.isError ? (
        <ErrorMessage
          message={errorText(q.error, t('errors.loadFailed'))}
          onRetry={() => void q.refetch()}
          retryLabel={t('common.retry')}
        />
      ) : !q.data || !sys.data ? (
        <Skeleton className="h-96" />
      ) : (
        <div className="flex flex-col gap-5">
          <SpeedBlock s={q.data} sys={sys.data} />
          <TeamBlock s={q.data} />
          <EnginesBlock s={q.data} />
          <SpendingBlock s={q.data} />
          <Block id="keys">
            <CloudKeys testPrefix="settings-key" />
          </Block>
          <VideoBlock s={q.data} />
          <NotificationsBlock s={q.data} />
          <FoldersBlock s={q.data} />
          <BackupBlock />
          <ModelsBlock sys={sys.data} />
          <SupportBlock />
        </div>
      )}
    </div>
  );
}

function Block({
  id,
  children,
  aside,
}: {
  id: (typeof SECTIONS)[number];
  children: ReactNode;
  aside?: ReactNode;
}) {
  const { t } = useTranslation();
  return (
    <section id={`settings-${id}`} className="scroll-mt-20" data-testid={`settings-section-${id}`}>
      <Section title={t(`settings.${id}.title`)} aside={aside}>
        <p className="-mt-1 mb-4 max-w-prose text-sm leading-relaxed text-muted">
          {t(`settings.${id}.body`)}
        </p>
        {children}
      </Section>
    </section>
  );
}

function Toggle({
  checked,
  onChange,
  label,
  hint,
  testId,
  disabled,
}: {
  checked: boolean;
  onChange: (v: boolean) => void;
  label: ReactNode;
  hint?: ReactNode;
  testId?: string;
  disabled?: boolean;
}) {
  return (
    <label className="flex cursor-pointer items-start gap-3 py-1.5">
      <input
        type="checkbox"
        className="mt-1 size-4 accent-[var(--color-accent)]"
        checked={checked}
        disabled={disabled}
        onChange={(e) => onChange(e.target.checked)}
        data-testid={testId}
      />
      <span className="flex flex-col">
        <span className="text-sm font-medium">{label}</span>
        {hint && <span className="text-xs text-muted">{hint}</span>}
      </span>
    </label>
  );
}

// --- speed -------------------------------------------------------------------------------

function SpeedBlock({ s, sys }: { s: Settings; sys: SystemInfo }) {
  const save = useSave();
  return (
    <Block id="speed">
      <PresetPicker
        sys={sys}
        value={s.preset}
        onPick={(p) => save.mutate({ preset: p })}
        testPrefix="settings-preset-"
      />
    </Block>
  );
}

// --- team --------------------------------------------------------------------------------

const TEAMS = ['lean11', 'full17', 'custom'] as const;

function TeamBlock({ s }: { s: Settings }) {
  const { t } = useTranslation();
  const save = useSave();
  const current = s.team_preset ?? 'lean11';
  const [view, setView] = useState<(typeof TEAMS)[number]>(current);
  const team = useQuery({ queryKey: ['team', view], queryFn: () => api.team(view) });
  const [editing, setEditing] = useState(false);
  return (
    <Block
      id="team"
      aside={
        <Button variant="ghost" size="sm" asChild>
          <Link to="/compare#experiment" data-testid="settings-team-experiment">
            {t('settings.team.experiment')}
          </Link>
        </Button>
      }
    >
      <div
        role="radiogroup"
        aria-label={t('settings.team.title')}
        className="grid gap-3 sm:grid-cols-3"
      >
        {TEAMS.map((name) => (
          <button
            key={name}
            type="button"
            role="radio"
            aria-checked={current === name}
            data-testid={`settings-team-${name}`}
            onClick={() => {
              setView(name);
              if (name !== 'custom' || s.custom_team) save.mutate({ team_preset: name });
              else setEditing(true);
            }}
            className={
              'flex flex-col gap-1 rounded-xl border p-4 text-start transition-colors ' +
              (current === name
                ? 'border-accent bg-accent-soft'
                : 'border-border hover:border-accent/60')
            }
          >
            <span className="flex items-center gap-2 font-semibold">
              {t(`settings.team.${name}.name`)}
              {current === name && <Badge tone="accent">{t('settings.team.inUse')}</Badge>}
            </span>
            <span className="text-sm text-muted">{t(`settings.team.${name}.body`)}</span>
          </button>
        ))}
      </div>
      <p className="mt-3 text-sm text-muted">{t('settings.team.newOnly')}</p>
      <div className="mt-4">
        <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-sm font-semibold">
            {t('settings.team.whoDoesWhat', { name: t(`settings.team.${view}.name`) })}
          </h3>
          {view === 'custom' && (
            <Button
              size="sm"
              variant="secondary"
              onClick={() => setEditing(true)}
              data-testid="settings-team-edit"
            >
              {t('settings.team.edit')}
            </Button>
          )}
        </div>
        {!team.data ? (
          <Skeleton className="h-24" />
        ) : (
          <ul
            className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3"
            data-testid="settings-team-agents"
          >
            {team.data.agents.map((a) => (
              <li key={a.id} className="rounded-lg border border-border px-3 py-2 text-sm">
                <p className="font-medium">{a.title}</p>
                {(a.roles.length > 1 ||
                  !a.title.toLowerCase().startsWith(a.roles[0].split('_')[0])) && (
                  <p className="text-xs text-muted">
                    {a.roles.map((r) => t(`settings.roles.${r}`, { defaultValue: r })).join(', ')}
                  </p>
                )}
              </li>
            ))}
            {team.data.code_roles.length > 0 && (
              <li className="rounded-lg border border-dashed border-border px-3 py-2 text-sm">
                <p className="font-medium">{t('settings.team.code')}</p>
                <p className="text-xs text-muted">
                  {team.data.code_roles
                    .map((r) => t(`settings.roles.${r}`, { defaultValue: r }))
                    .join(', ')}
                </p>
              </li>
            )}
          </ul>
        )}
      </div>
      {editing && (
        <CustomTeamEditor
          start={s.custom_team ?? null}
          onClose={() => setEditing(false)}
          onSave={(custom) =>
            save.mutate(
              { custom_team: custom, team_preset: 'custom' },
              {
                onSuccess: () => {
                  setEditing(false);
                  setView('custom');
                },
              },
            )
          }
          saving={save.isPending}
        />
      )}
    </Block>
  );
}

function CustomTeamEditor({
  start,
  onClose,
  onSave,
  saving,
}: {
  start: Record<string, CustomAgent> | null;
  onClose: () => void;
  onSave: (c: Record<string, CustomAgent>) => void;
  saving: boolean;
}) {
  const { t } = useTranslation();
  const lean = useQuery({ queryKey: ['team', 'lean11'], queryFn: () => api.team('lean11') });
  const roles = useQuery({ queryKey: ['teamRoles'], queryFn: api.teamRoles });
  const [agents, setAgents] = useState<Record<string, CustomAgent> | null>(start);
  if (!agents && lean.data) {
    const init: Record<string, CustomAgent> = {};
    for (const a of lean.data.agents)
      init[a.id] = { title: a.title, roles: a.roles, tier: a.tier as CustomAgent['tier'] };
    setAgents(init);
  }
  const owner = (role: string) =>
    Object.entries(agents ?? {}).find(([, a]) => a.roles.includes(role))?.[0] ?? '';
  const assign = (role: string, to: string) =>
    setAgents((cur) => {
      const next: Record<string, CustomAgent> = {};
      for (const [k, a] of Object.entries(cur ?? {}))
        next[k] = { ...a, roles: a.roles.filter((r) => r !== role).concat(k === to ? [role] : []) };
      return next;
    });
  const addAgent = () =>
    setAgents((cur) => {
      const n = Object.keys(cur ?? {}).length + 1;
      return {
        ...(cur ?? {}),
        [`agent_${Date.now()}`]: {
          title: t('settings.team.newAgent', { n }),
          roles: [],
          tier: 'worker',
        },
      };
    });
  const codeCapable = ['marketing_ops', 'video_producer'];
  return (
    <Dialog
      open
      onOpenChange={(o) => !o && onClose()}
      title={t('settings.team.editTitle')}
      description={t('settings.team.editBody')}
      testId="custom-team-dialog"
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            {t('common.cancel')}
          </Button>
          <Button
            disabled={!agents || saving}
            onClick={() => agents && onSave(agents)}
            data-testid="custom-team-save"
          >
            {t('settings.team.saveCustom')}
          </Button>
        </>
      }
    >
      {!agents || !roles.data ? (
        <Skeleton className="h-60" />
      ) : (
        <div className="flex flex-col gap-4">
          <div className="flex flex-col gap-2">
            {Object.entries(agents).map(([k, a]) => (
              <div key={k} className="flex items-center gap-2">
                <Input
                  aria-label={t('settings.team.agentName')}
                  className="min-w-0 flex-1"
                  value={a.title}
                  onChange={(e) => setAgents({ ...agents, [k]: { ...a, title: e.target.value } })}
                />
                <Select
                  aria-label={t('settings.team.agentTier')}
                  className="w-44! shrink-0"
                  value={a.tier}
                  onChange={(e) =>
                    setAgents({
                      ...agents,
                      [k]: { ...a, tier: e.target.value as CustomAgent['tier'] },
                    })
                  }
                >
                  <option value="strategic">{t('settings.team.tierStrategic')}</option>
                  <option value="worker">{t('settings.team.tierWorker')}</option>
                </Select>
              </div>
            ))}
            <Button variant="secondary" size="sm" className="self-start" onClick={addAgent}>
              {t('settings.team.addAgent')}
            </Button>
          </div>
          <table className="w-full text-sm">
            <thead>
              <tr className="text-start text-xs text-muted">
                <th className="py-1 text-start font-medium">{t('settings.team.role')}</th>
                <th className="py-1 text-start font-medium">{t('settings.team.doneBy')}</th>
              </tr>
            </thead>
            <tbody>
              {roles.data.roles.map((r) => (
                <tr key={r} className="border-t border-border">
                  <td className="py-1.5 pe-2">{t(`settings.roles.${r}`, { defaultValue: r })}</td>
                  <td className="py-1.5">
                    <Select
                      aria-label={t('settings.team.doneByFor', {
                        role: t(`settings.roles.${r}`, { defaultValue: r }),
                      })}
                      value={owner(r)}
                      onChange={(e) => assign(r, e.target.value)}
                      data-testid={`custom-role-${r}`}
                    >
                      {codeCapable.includes(r) && (
                        <option value="">{t('settings.team.asCode')}</option>
                      )}
                      {!codeCapable.includes(r) && !owner(r) && <option value="">—</option>}
                      {Object.entries(agents).map(([k, a]) => (
                        <option key={k} value={k}>
                          {a.title}
                        </option>
                      ))}
                    </Select>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Dialog>
  );
}

// --- AI engines --------------------------------------------------------------------------

const PROVIDERS = ['ollama', 'anthropic', 'openai_compatible'] as const;

function TierEditor({ tier, s }: { tier: 'strategic' | 'worker'; s: Settings }) {
  const { t } = useTranslation();
  const save = useSave();
  const cur = s[tier] as TierSetting;
  const override = tier === 'strategic' ? s.strategic_override : s.worker_override;
  const [provider, setProvider] = useState(cur.provider);
  const [model, setModel] = useState(override ? cur.model : '');
  const [baseUrl, setBaseUrl] = useState(cur.base_url ?? '');
  const paid = provider === 'anthropic' || provider === 'openai_compatible';
  const local = !paid;
  const dirty =
    provider !== cur.provider ||
    model !== (override ? cur.model : '') ||
    baseUrl !== (cur.base_url ?? '');
  return (
    <div
      className="flex flex-col gap-3 rounded-xl border border-border p-4"
      data-testid={`settings-tier-${tier}`}
    >
      <div>
        <p className="font-semibold">{t(`settings.engines.${tier}`)}</p>
        <p className="text-xs text-muted">{t(`settings.engines.${tier}Hint`)}</p>
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label={t('settings.engines.provider')}>
          {({ id }) => (
            <Select
              id={id}
              value={provider === 'fake' ? 'ollama' : provider}
              onChange={(e) => setProvider(e.target.value as TierSetting['provider'])}
              data-testid={`settings-provider-${tier}`}
            >
              {PROVIDERS.map((p) => (
                <option key={p} value={p}>
                  {t(`settings.engines.providers.${p}`)}
                </option>
              ))}
            </Select>
          )}
        </Field>
        <Field
          label={t('settings.engines.model')}
          hint={
            local
              ? t('settings.engines.modelHintLocal', { model: cur.model })
              : t('settings.engines.modelHintCloud')
          }
        >
          {({ id, describedBy }) => (
            <Input
              id={id}
              aria-describedby={describedBy}
              dir="ltr"
              value={model}
              placeholder={local ? cur.model : ''}
              onChange={(e) => setModel(e.target.value)}
            />
          )}
        </Field>
        {provider === 'openai_compatible' && (
          <Field
            label={t('settings.engines.baseUrl')}
            hint={t('settings.engines.baseUrlHint')}
            className="sm:col-span-2"
          >
            {({ id, describedBy }) => (
              <Input
                id={id}
                aria-describedby={describedBy}
                dir="ltr"
                value={baseUrl}
                onChange={(e) => setBaseUrl(e.target.value)}
              />
            )}
          </Field>
        )}
      </div>
      {paid && <Message tone="warn">{t('settings.engines.paidNote')}</Message>}
      <Button
        size="sm"
        className="self-start"
        disabled={!dirty || save.isPending || (paid && !model.trim())}
        onClick={() => save.mutate({ [tier]: { provider, model, base_url: baseUrl || null } })}
        data-testid={`settings-tier-${tier}-save`}
      >
        {t('common.save')}
      </Button>
    </div>
  );
}

function EnginesBlock({ s }: { s: Settings }) {
  return (
    <Block id="engines">
      <div className="grid gap-4 lg:grid-cols-2">
        <TierEditor
          tier="strategic"
          s={s}
          key={`st-${s.strategic?.provider}-${s.strategic?.model}`}
        />
        <TierEditor tier="worker" s={s} key={`wk-${s.worker?.provider}-${s.worker?.model}`} />
      </div>
    </Block>
  );
}

// --- spending ----------------------------------------------------------------------------

function SpendingBlock({ s }: { s: Settings }) {
  const { t } = useTranslation();
  const save = useSave();
  const [cap, setCap] = useState(String(s.max_spend_usd ?? 0));
  const [confirm, setConfirm] = useState(false);
  const n = Number(cap);
  const valid = cap.trim() !== '' && Number.isFinite(n) && n >= 0;
  return (
    <Block id="spending">
      <div className="flex flex-wrap items-end gap-3">
        <Field
          label={t('settings.spending.cap')}
          hint={t('settings.spending.spent', { usd: (s.spent_usd ?? 0).toFixed(2) })}
        >
          {({ id, describedBy }) => (
            <div className="flex items-center gap-2">
              <span aria-hidden="true">$</span>
              <Input
                id={id}
                aria-describedby={describedBy}
                inputMode="decimal"
                className="w-32"
                value={cap}
                onChange={(e) => setCap(e.target.value)}
                data-testid="settings-cap"
              />
            </div>
          )}
        </Field>
        <Button
          disabled={!valid || n === s.max_spend_usd || save.isPending}
          onClick={() =>
            n > (s.max_spend_usd ?? 0) ? setConfirm(true) : save.mutate({ max_spend_usd: n })
          }
          data-testid="settings-cap-save"
        >
          {t('common.save')}
        </Button>
      </div>
      <Dialog
        open={confirm}
        onOpenChange={setConfirm}
        title={t('settings.spending.confirmTitle')}
        description={t('settings.spending.confirmBody', { usd: n.toFixed(2) })}
        testId="settings-cap-confirm"
        footer={
          <>
            <Button variant="ghost" onClick={() => setConfirm(false)}>
              {t('common.cancel')}
            </Button>
            <Button
              data-testid="settings-cap-yes"
              onClick={() => {
                setConfirm(false);
                save.mutate({ max_spend_usd: n });
              }}
            >
              {t('settings.spending.confirmYes', { usd: n.toFixed(2) })}
            </Button>
          </>
        }
      />
    </Block>
  );
}

// --- video -------------------------------------------------------------------------------

const FORMATS = ['9:16', '1:1', '16:9'] as const;
const FKEY = { '9:16': '9x16', '1:1': '1x1', '16:9': '16x9' } as const;

function VideoBlock({ s }: { s: Settings }) {
  const { t } = useTranslation();
  const save = useSave();
  // Local copy so toggles flip at once; the server's answer replaces it.
  const [v, setV] = useState(s.video!);
  const [askCloud, setAskCloud] = useState(false);
  const set = (patch: Partial<typeof v>) => {
    setV((cur) => ({ ...cur, ...patch }));
    save.mutate({ video: { ...patch } }, { onError: () => setV(s.video!) });
  };
  return (
    <Block id="video">
      <div className="flex flex-col gap-4">
        <Field label={t('settings.video.quality')}>
          {({ id }) => (
            <Select
              id={id}
              className="max-w-xs"
              value={v.quality}
              onChange={(e) => set({ quality: e.target.value as typeof v.quality })}
              data-testid="settings-video-quality"
            >
              <option value="standard">{t('settings.video.standard')}</option>
              <option value="draft">{t('settings.video.draft')}</option>
              {v.quality === 'preview' && (
                <option value="preview">{t('settings.video.preview')}</option>
              )}
            </Select>
          )}
        </Field>
        <fieldset>
          <legend className="text-sm font-medium">{t('settings.video.formats')}</legend>
          <div className="mt-1 flex flex-wrap gap-4">
            {FORMATS.map((f) => (
              <Toggle
                key={f}
                label={t(`settings.video.format.${FKEY[f]}`)}
                checked={v.formats.includes(f)}
                disabled={v.formats.length === 1 && v.formats.includes(f)}
                onChange={(on) =>
                  set({ formats: on ? [...v.formats, f] : v.formats.filter((x) => x !== f) })
                }
                testId={`settings-format-${f.replace(':', 'x')}`}
              />
            ))}
          </div>
        </fieldset>
        <Toggle
          label={t('settings.video.voice')}
          hint={t('settings.video.voiceHint')}
          checked={v.voice}
          onChange={(on) => set({ voice: on })}
          testId="settings-video-voice"
        />
        <Toggle
          label={t('settings.video.sketches')}
          hint={t('settings.video.sketchesHint')}
          checked={v.sketches}
          onChange={(on) => set({ sketches: on })}
          testId="settings-video-sketches"
        />
        <Toggle
          label={t('settings.video.cloudVoice')}
          hint={t('settings.video.cloudVoiceHint', {
            usd: (s.cloud_voice_usd_per_ad ?? 0).toFixed(3),
          })}
          checked={v.cloud_voice}
          onChange={(on) => (on ? setAskCloud(true) : set({ cloud_voice: false }))}
          testId="settings-video-cloud-voice"
        />
      </div>
      <Dialog
        open={askCloud}
        onOpenChange={setAskCloud}
        title={t('settings.video.cloudVoiceConfirmTitle')}
        description={t('settings.video.cloudVoiceConfirmBody', {
          usd: (s.cloud_voice_usd_per_ad ?? 0).toFixed(3),
          cap: (s.max_spend_usd ?? 0).toFixed(2),
        })}
        testId="settings-cloud-voice-confirm"
        footer={
          <>
            <Button variant="ghost" onClick={() => setAskCloud(false)}>
              {t('common.cancel')}
            </Button>
            <Button
              onClick={() => {
                setAskCloud(false);
                set({ cloud_voice: true });
              }}
            >
              {t('settings.video.cloudVoiceYes')}
            </Button>
          </>
        }
      />
    </Block>
  );
}

// --- notifications / folders -------------------------------------------------------------

function NotificationsBlock({ s }: { s: Settings }) {
  const { t } = useTranslation();
  const save = useSave();
  return (
    <Block id="notifications">
      <Toggle
        label={t('settings.notifications.toggle')}
        checked={s.notifications ?? true}
        onChange={(on) => save.mutate({ notifications: on })}
        testId="settings-notifications"
      />
    </Block>
  );
}

function FoldersBlock({ s }: { s: Settings }) {
  const { t } = useTranslation();
  const save = useSave();
  const [dir, setDir] = useState(s.campaigns_dir);
  return (
    <Block id="folders">
      <div className="flex flex-col gap-4">
        <Field label={t('settings.folders.campaigns')} hint={t('settings.folders.campaignsHint')}>
          {({ id, describedBy }) => (
            <div className="flex flex-wrap gap-2">
              <Input
                id={id}
                aria-describedby={describedBy}
                dir="ltr"
                className="min-w-0 flex-1 basis-72"
                value={dir}
                onChange={(e) => setDir(e.target.value)}
                data-testid="settings-campaigns-dir"
              />
              <Button
                variant="secondary"
                disabled={!dir.trim() || dir === s.campaigns_dir || save.isPending}
                onClick={() => save.mutate({ campaigns_dir: dir })}
              >
                {t('common.save')}
              </Button>
            </div>
          )}
        </Field>
        <div className="text-sm">
          <p className="font-medium">{t('settings.folders.appData')}</p>
          <p className="break-all text-muted" dir="ltr">
            {s.app_data_dir}
          </p>
        </div>
      </div>
    </Block>
  );
}

// --- backup / restore --------------------------------------------------------------------

function BackupBlock() {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const toast = useToast();
  const [withCampaigns, setWithCampaigns] = useState(true);
  const [busy, setBusy] = useState(false);
  const [file, setFile] = useState<File | null>(null);
  const input = useRef<HTMLInputElement>(null);
  const restore = useMutation({
    mutationFn: (f: File) => api.restore(f),
    onSuccess: (r) => {
      setFile(null);
      void qc.invalidateQueries();
      toast(
        r.kept_existing ? t('settings.backup.restoredKept') : t('settings.backup.restored'),
        'ok',
      );
    },
    onError: (e) => {
      setFile(null);
      toast(errorText(e, t('settings.backup.restoreFailed')), 'danger');
    },
  });
  const backup = async () => {
    setBusy(true);
    try {
      await download(`/api/backup?campaigns=${withCampaigns ? 1 : 0}`, 'AdTeam-backup.zip');
      toast(t('settings.backup.made'), 'ok');
    } catch (e) {
      toast(errorText(e, t('settings.backup.failed')), 'danger');
    } finally {
      setBusy(false);
    }
  };
  return (
    <Block id="backup">
      <div className="flex flex-col gap-4">
        <div className="flex flex-wrap items-center gap-3">
          <Button onClick={() => void backup()} disabled={busy} data-testid="settings-backup">
            <IconDownload className="size-4" />{' '}
            {busy ? t('settings.backup.making') : t('settings.backup.make')}
          </Button>
          <Toggle
            label={t('settings.backup.withCampaigns')}
            checked={withCampaigns}
            onChange={setWithCampaigns}
          />
        </div>
        <p className="text-xs text-muted">{t('settings.backup.notIncluded')}</p>
        <div>
          <input
            ref={input}
            type="file"
            accept=".zip,application/zip"
            className="sr-only"
            data-testid="settings-restore-file"
            onChange={(e) => {
              setFile(e.target.files?.[0] ?? null);
              e.target.value = '';
            }}
          />
          <Button
            variant="secondary"
            onClick={() => input.current?.click()}
            disabled={restore.isPending}
          >
            <IconUpload className="size-4" />{' '}
            {restore.isPending ? t('settings.backup.restoring') : t('settings.backup.restore')}
          </Button>
        </div>
      </div>
      <Dialog
        open={Boolean(file) && !restore.isPending}
        onOpenChange={(o) => !o && setFile(null)}
        title={t('settings.backup.confirmTitle')}
        description={t('settings.backup.confirmBody', { name: file?.name ?? '' })}
        testId="settings-restore-confirm"
        footer={
          <>
            <Button variant="ghost" onClick={() => setFile(null)}>
              {t('common.cancel')}
            </Button>
            <Button onClick={() => file && restore.mutate(file)} data-testid="settings-restore-yes">
              {t('settings.backup.confirmYes')}
            </Button>
          </>
        }
      />
    </Block>
  );
}

// --- models / support --------------------------------------------------------------------

function ModelsBlock({ sys }: { sys: SystemInfo }) {
  const { t } = useTranslation();
  const o = sys.ollama;
  const list = o.required.length ? o.required : o.models;
  return (
    <Block id="models">
      <ul className="flex flex-col gap-3">
        {list.map((m) => (
          <ModelRow
            key={m}
            model={m}
            missing={o.missing.includes(m)}
            disabled={!o.running}
            update={!o.missing.includes(m)}
          />
        ))}
      </ul>
      {!o.running && <p className="mt-2 text-sm text-muted">{t('setup.models.engineFirst')}</p>}
    </Block>
  );
}

function SupportBlock() {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  const diag = useQuery({
    queryKey: ['diagnostics'],
    queryFn: api.diagnostics,
    enabled: open,
    staleTime: 0,
  });
  return (
    <Block id="support">
      <div className="flex flex-wrap gap-3">
        <Button variant="secondary" asChild>
          <Link to="/settings/tracker" data-testid="settings-open-tracker">
            {t('settings.support.tracker')}
          </Link>
        </Button>
        <Button
          variant="secondary"
          onClick={() => setOpen(true)}
          data-testid="settings-diagnostics"
        >
          {t('settings.support.diagnostics')}
        </Button>
      </div>
      <Dialog
        open={open}
        onOpenChange={setOpen}
        title={t('settings.support.diagTitle')}
        description={t('settings.support.diagBody')}
        testId="settings-diagnostics-dialog"
        footer={
          <>
            <Button variant="ghost" onClick={() => setOpen(false)}>
              {t('common.close')}
            </Button>
            {diag.data && (
              <CopyButton
                text={diag.data}
                label={t('settings.support.copy')}
                testId="settings-diagnostics-copy"
              />
            )}
          </>
        }
      >
        {diag.data ? (
          <pre
            className="max-h-72 overflow-auto whitespace-pre-wrap rounded-lg bg-surface-2 p-3 text-xs"
            dir="ltr"
            data-testid="settings-diagnostics-text"
          >
            {diag.data}
          </pre>
        ) : (
          <Skeleton className="h-40" />
        )}
      </Dialog>
    </Block>
  );
}
