import { clsx } from "clsx";
import { Search, ShieldAlert } from "lucide-react";
import { useMemo, useState } from "react";
import { adminText } from "@/admin/content";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { PageHeader } from "@/components/layout/PageHeader";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardHeader } from "@/components/ui/Card";
import { Field, Input, Select } from "@/components/ui/Field";
import { Modal } from "@/components/ui/Modal";
import { ErrorState, Skeleton } from "@/components/ui/States";
import { useAuth } from "@/context/AuthContext";
import { useToast } from "@/context/ToastContext";
import { useApi } from "@/hooks/useApi";
import { useT } from "@/i18n/I18nProvider";
import { api } from "@/lib/api";
import { formatDate, formatNumber, timeAgo } from "@/lib/format";
import type { AdminOverview, AdminWorkspace } from "@/lib/types";
import { MONTH_PRESETS, addMonths, toIsoDate } from "@/lib/months";

function Kpi({
  label,
  value,
  sub,
}: {
  label: string;
  value: number;
  sub?: string;
}) {
  return (
    <Card className="p-3.5">
      <div className="truncate text-xs text-subtle">{label}</div>
      <div className="mt-1 text-xl font-semibold tabular text-fg">
        {formatNumber(value)}
      </div>
      {sub && <div className="mt-0.5 truncate text-2xs text-subtle">{sub}</div>}
    </Card>
  );
}

function SignupBars({ data }: { data: AdminOverview["signups"] }) {
  const max = Math.max(1, ...data.map((d) => d.count));
  return (
    <div
      className="flex h-32 items-end gap-[3px]"
      role="img"
      aria-label={data.map((d) => `${d.day}: ${d.count}`).join(", ")}
    >
      {data.map((d) => (
        <div
          key={d.day}
          className="group relative flex h-full flex-1 items-end"
        >
          <div
            className={clsx(
              "w-full rounded-t-sm",
              d.count ? "bg-accent" : "bg-surface-3",
            )}
            style={{ height: `${Math.max(3, (d.count / max) * 100)}%` }}
          />
          <span className="pointer-events-none absolute -top-6 start-1/2 hidden -translate-x-1/2 whitespace-nowrap rounded bg-surface-3 px-1.5 py-0.5 text-2xs text-fg group-hover:block">
            {formatDate(d.day)} · {d.count}
          </span>
        </div>
      ))}
    </div>
  );
}

/** Super admin: every customer of this installation, their plan and usage. */
export default function AdminPage() {
  const { lang } = useT();
  const a = adminText(lang.code);
  const { state } = useAuth();
  const toast = useToast();
  const [query, setQuery] = useState("");
  const [planFilter, setPlanFilter] = useState<"" | "free" | "pro">("");
  const [proFor, setProFor] = useState<AdminWorkspace | null>(null);
  const [disableFor, setDisableFor] = useState<AdminWorkspace | null>(null);
  const [tick, setTick] = useState(0);
  const isAdmin =
    state.status === "signed-in" && state.session.user.is_superadmin;
  const myId = state.status === "signed-in" ? state.session.user.id : null;

  const overview = useApi(
    () => (isAdmin ? api.admin.overview() : Promise.resolve(undefined)),
    [isAdmin, tick],
  );
  const list = useApi(
    () =>
      isAdmin
        ? api.admin.workspaces({ plan: planFilter })
        : Promise.resolve([]),
    [isAdmin, planFilter, tick],
  );
  const refresh = () => setTick((t) => t + 1);

  const rows = useMemo(() => {
    const q = query.trim().toLowerCase();
    const all = list.data ?? [];
    if (!q) return all;
    return all.filter((w) =>
      `${w.name} ${w.owner?.name ?? ""} ${w.owner?.email ?? ""}`
        .toLowerCase()
        .includes(q),
    );
  }, [list.data, query]);

  if (!isAdmin) {
    return (
      <>
        <PageHeader title={a.title} />
        <Card className="flex items-start gap-3 p-5 text-[13px] text-muted">
          <ShieldAlert className="h-5 w-5 shrink-0 text-warn" aria-hidden />
          {a.forbidden}
        </Card>
      </>
    );
  }

  const o = overview.data;
  return (
    <>
      <PageHeader
        title={a.title}
        description={a.desc}
        fetching={overview.loading || list.loading}
      />

      {o?.default_plan === "pro" && (
        <p className="mb-4 rounded-md border border-warn/25 bg-warn/5 px-3 py-2 text-xs text-muted">
          {a.defaultPlanPro}
        </p>
      )}

      {overview.error && !o ? (
        <Card>
          <ErrorState error={overview.error} onRetry={overview.reload} />
        </Card>
      ) : (
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          {o ? (
            <>
              <Kpi label={a.kpi.customers} value={o.users} />
              <Kpi label={a.kpi.new7} value={o.users_new_7d} />
              <Kpi label={a.kpi.new30} value={o.users_new_30d} />
              <Kpi label={a.kpi.active7} value={o.users_active_7d} />
              <Kpi
                label={a.kpi.pro}
                value={o.workspaces_pro}
                sub={`/ ${formatNumber(o.workspaces)}`}
              />
              <Kpi label={a.kpi.live} value={o.workspaces_live} />
              <Kpi label={a.kpi.apps} value={o.applications} />
              <Kpi label={a.kpi.sdkUsers} value={o.sdk_users} />
            </>
          ) : (
            Array.from({ length: 8 }).map((_, i) => (
              <Skeleton key={i} className="h-20 rounded-lg" />
            ))
          )}
        </div>
      )}

      {o && (
        <Card className="mt-4">
          <CardHeader title={a.signups} description={a.signupsDesc} />
          <div className="p-4 pt-6">
            <SignupBars data={o.signups} />
          </div>
        </Card>
      )}

      <Card className="mt-4">
        <CardHeader
          title={a.customers}
          actions={
            <>
              <div className="relative">
                <Search
                  className="pointer-events-none absolute start-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-subtle"
                  aria-hidden
                />
                <Input
                  type="search"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  placeholder={a.search}
                  aria-label={a.search}
                  className="w-64 ps-8"
                />
              </div>
              <Select
                value={planFilter}
                onChange={(e) =>
                  setPlanFilter(e.target.value as "" | "free" | "pro")
                }
                aria-label={a.col.plan}
              >
                <option value="">{a.planAll}</option>
                <option value="free">Free</option>
                <option value="pro">Pro</option>
              </Select>
            </>
          }
        />
        <div className="mt-3 overflow-x-auto">
          {list.error && !list.data ? (
            <ErrorState error={list.error} onRetry={list.reload} />
          ) : (
            <table className="w-full min-w-[880px] text-[13px]">
              <thead>
                <tr className="border-y border-border text-xs text-subtle">
                  {[
                    a.col.workspace,
                    a.col.owner,
                    a.col.plan,
                    a.col.usage,
                    a.col.lastActive,
                    a.col.created,
                    a.col.actions,
                  ].map((h) => (
                    <th
                      key={h}
                      scope="col"
                      className="px-4 py-2 text-start font-medium"
                    >
                      {h}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {rows.map((w) => (
                  <tr
                    key={w.id}
                    className="border-b border-border align-top last:border-0"
                  >
                    <td className="px-4 py-3">
                      <div className="font-medium text-fg">{w.name}</div>
                      <div className="text-2xs text-subtle">
                        #{w.id} · {a.membersN.replace("{n}", String(w.members))}
                      </div>
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex items-center gap-1.5 text-fg">
                        {w.owner?.name ?? "—"}
                        {w.owner && !w.owner.is_active && (
                          <Badge tone="neg">{a.disabled}</Badge>
                        )}
                      </div>
                      <div className="text-2xs text-subtle">
                        {w.owner?.email}
                      </div>
                    </td>
                    <td className="px-4 py-3">
                      <Badge
                        tone={w.effective_plan === "pro" ? "accent" : "neutral"}
                      >
                        {w.effective_plan === "pro" ? "Pro" : "Free"}
                      </Badge>
                      {w.plan === "pro" && w.plan_until && (
                        <div className="mt-1 text-2xs text-subtle">
                          {a.until.replace(
                            "{date}",
                            formatDate(w.plan_until, true),
                          )}
                        </div>
                      )}
                      {w.has_subscription && (
                        <div className="mt-1 text-2xs text-subtle">
                          {a.stripe}
                        </div>
                      )}
                    </td>
                    <td className="px-4 py-3 text-xs text-muted">
                      <div>
                        {a.appsN.replace("{n}", formatNumber(w.applications))}
                      </div>
                      <div>
                        {w.live_integrations.length ? (
                          w.live_integrations.join(", ")
                        ) : (
                          <span className="text-subtle">{a.noLive}</span>
                        )}
                      </div>
                      <div>
                        {a.sdkN.replace("{n}", formatNumber(w.sdk_users))}
                      </div>
                    </td>
                    <td className="px-4 py-3 text-xs text-muted">
                      {w.last_active_at ? timeAgo(w.last_active_at) : a.never}
                    </td>
                    <td className="px-4 py-3 text-xs text-muted">
                      {formatDate(w.created_at, true)}
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex flex-wrap gap-1.5">
                        {w.plan === "pro" ? (
                          <Button
                            size="sm"
                            onClick={async () => {
                              await api.admin.setPlan(w.id, "free", null);
                              toast(a.saved);
                              refresh();
                            }}
                          >
                            {a.makeFree}
                          </Button>
                        ) : (
                          <Button
                            size="sm"
                            variant="primary"
                            onClick={() => setProFor(w)}
                          >
                            {a.makePro}
                          </Button>
                        )}
                        {w.owner &&
                          w.owner.id !== myId &&
                          (w.owner.is_active ? (
                            <Button
                              size="sm"
                              variant="danger"
                              onClick={() => setDisableFor(w)}
                            >
                              {a.disable}
                            </Button>
                          ) : (
                            <Button
                              size="sm"
                              onClick={async () => {
                                await api.admin.setUserActive(
                                  w.owner!.id,
                                  true,
                                );
                                toast(a.enabled);
                                refresh();
                              }}
                            >
                              {a.enable}
                            </Button>
                          ))}
                      </div>
                    </td>
                  </tr>
                ))}
                {list.data && rows.length === 0 && (
                  <tr>
                    <td
                      colSpan={7}
                      className="px-4 py-8 text-center text-subtle"
                    >
                      {a.empty}
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          )}
          {!list.data && !list.error && <Skeleton className="m-4 h-40" />}
        </div>
      </Card>

      {proFor && (
        <ProDialog
          workspace={proFor}
          onClose={() => setProFor(null)}
          onSaved={refresh}
        />
      )}

      <ConfirmDialog
        open={disableFor !== null}
        onClose={() => setDisableFor(null)}
        title={a.disableTitle.replace(
          "{email}",
          disableFor?.owner?.email ?? "",
        )}
        description={a.disableBody}
        confirmLabel={a.disable}
        onConfirm={async () => {
          if (!disableFor?.owner) return;
          await api.admin.setUserActive(disableFor.owner.id, false);
          toast(a.disabledToast);
          refresh();
        }}
      />
    </>
  );
}

function ProDialog({
  workspace,
  onClose,
  onSaved,
}: {
  workspace: AdminWorkspace;
  onClose: () => void;
  onSaved: () => void;
}) {
  const { lang } = useT();
  const a = adminText(lang.code);
  const toast = useToast();
  const [until, setUntil] = useState(() => toIsoDate(addMonths(new Date(), 1)));
  const [busy, setBusy] = useState(false);
  return (
    <Modal
      open
      onClose={onClose}
      title={a.planTitle.replace("{name}", workspace.name)}
      description={a.planBody}
      size="sm"
      footer={
        <>
          <Button onClick={onClose}>{a.cancel}</Button>
          <Button
            variant="primary"
            loading={busy}
            onClick={async () => {
              setBusy(true);
              try {
                await api.admin.setPlan(workspace.id, "pro", until || null);
                toast(a.saved);
                onSaved();
                onClose();
              } catch (e) {
                toast((e as Error).message);
                setBusy(false);
              }
            }}
          >
            {a.save}
          </Button>
        </>
      }
    >
      <div className="mb-3 flex flex-wrap gap-1.5">
        {MONTH_PRESETS.map((m) => {
          const value = toIsoDate(addMonths(new Date(), m));
          return (
            <button
              key={m}
              type="button"
              onClick={() => setUntil(value)}
              className={clsx(
                "rounded-full border px-2.5 py-1 text-xs",
                until === value
                  ? "border-accent bg-accent/10 text-accent"
                  : "border-border text-muted hover:text-fg",
              )}
            >
              {m === 1 ? a.month1 : a.monthsN.replace("{n}", String(m))}
            </button>
          );
        })}
      </div>
      <Field label={a.planUntil} htmlFor="pro-until" hint={a.planUntilHint}>
        <Input
          id="pro-until"
          type="date"
          value={until}
          onChange={(e) => setUntil(e.target.value)}
        />
      </Field>
    </Modal>
  );
}
