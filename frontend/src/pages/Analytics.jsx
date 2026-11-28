import { useMemo, useState } from "react";
import { useNavigate } from "react-router";
import { getMinistryAnalytics, getReasonAnalytics, getSectorAnalytics, getStateAnalytics } from "../api/analytics";
import { getFilterOptions } from "../api/risk";
import HorizontalRiskBars from "../components/charts/HorizontalRiskBars";
import ErrorState from "../components/common/ErrorState";
import LoadingState from "../components/common/LoadingState";
import { ProvenanceCounts } from "../components/common/ProvenanceBadge";
import Topbar from "../components/layout/Topbar";
import { useApiData } from "../hooks/useApiData";

const CHART_ROWS = 12;
const NOISY_BELOW = 5;

const TABS = {
  ministries: {
    label: "Ministries",
    singular: "Ministry",
    fetcher: getMinistryAnalytics,
    nameKey: "ministry",
    columns: [
      { key: "projects", label: "Projects" },
      { key: "average_risk", label: "Avg Risk" },
      { key: "high_risk_percentage", label: "High/Critical %" },
      { key: "average_delay_months", label: "Avg Delay (mo)" },
      { key: "cost_escalation_percentage", label: "Cost Escalation %" },
      {
        key: "top_delay_reason",
        label: "Top Delay Reason",
        render: (r) => (r.top_delay_reason ? `${r.top_delay_reason} (${r.top_delay_reason_share}%)` : "—"),
      },
    ],
  },
  sectors: {
    label: "Sectors",
    singular: "Sector",
    fetcher: getSectorAnalytics,
    nameKey: "sector",
    columns: [
      { key: "projects", label: "Projects" },
      { key: "average_risk", label: "Avg Risk" },
      { key: "high_risk_percentage", label: "High/Critical %" },
      {
        key: "top_delay_reason",
        label: "Top Delay Reason",
        render: (r) => (r.top_delay_reason ? `${r.top_delay_reason} (${r.top_delay_reason_share}%)` : "—"),
      },
    ],
  },
  states: {
    label: "States",
    singular: "State",
    fetcher: getStateAnalytics,
    nameKey: "state",
    columns: [
      { key: "projects", label: "Projects" },
      { key: "average_risk", label: "Avg Risk" },
      { key: "critical_projects", label: "Critical Projects" },
    ],
  },
};

export default function Analytics() {
  const [tab, setTab] = useState("ministries");

  return (
    <div>
      <Topbar title="Analytics" subtitle="Ministry, sector and state risk benchmarking, and the reasons behind delays" />

      <div className="mb-4 inline-flex rounded-lg border border-border bg-surface p-1 text-sm">
        {[...Object.entries(TABS), ["reasons", { label: "Delay Reasons" }]].map(([key, { label }]) => (
          <button
            key={key}
            onClick={() => setTab(key)}
            className={`rounded-md px-4 py-1.5 transition-colors ${
              tab === key ? "bg-accent-soft font-medium text-accent" : "text-text-muted hover:text-text"
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {tab === "reasons" ? <ReasonsTab /> : <AnalyticsTab key={tab} config={TABS[tab]} />}
    </div>
  );
}

function AnalyticsTab({ config }) {
  const { nameKey, columns, fetcher, label, singular } = config;
  const result = useApiData(fetcher, []);
  const [sort, setSort] = useState({ key: "average_risk", order: "desc" });
  const [filter, setFilter] = useState("");

  const chartRows = useMemo(
    () =>
      [...(result.data ?? [])]
        .filter((r) => r.projects >= NOISY_BELOW)
        .sort((a, b) => b.average_risk - a.average_risk)
        .slice(0, CHART_ROWS),
    [result.data]
  );

  const tableRows = useMemo(() => {
    const needle = filter.trim().toLowerCase();
    const rows = (result.data ?? []).filter((r) => !needle || r[nameKey].toLowerCase().includes(needle));
    return rows.sort((a, b) => {
      const av = a[sort.key];
      const bv = b[sort.key];
      const cmp =
        typeof av === "string" || typeof bv === "string" ? String(av ?? "").localeCompare(String(bv ?? "")) : av - bv;
      return sort.order === "asc" ? cmp : -cmp;
    });
  }, [result.data, filter, sort, nameKey]);

  function toggleSort(key) {
    setSort((s) => (s.key === key ? { key, order: s.order === "asc" ? "desc" : "asc" } : { key, order: "desc" }));
  }

  if (result.loading) return <LoadingState />;
  if (result.error) return <ErrorState error={result.error} onRetry={result.refetch} />;

  const sortHeaders = [{ key: nameKey, label: singular }, ...columns];

  return (
    <div className="space-y-4">
      <div className="rounded-xl border border-border bg-surface p-4">
        <h2 className="mb-1 text-sm font-semibold">Highest Average Risk — Top {chartRows.length}</h2>
        <p className="mb-3 text-xs text-text-muted">
          Only entries with at least {NOISY_BELOW} projects are charted; smaller samples are noisy.
        </p>
        <HorizontalRiskBars rows={chartRows} labelKey={nameKey} />
      </div>

      <div className="overflow-hidden rounded-xl border border-border bg-surface">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border p-4">
          <h2 className="text-sm font-semibold">
            All {label} ({tableRows.length})
          </h2>
          <input
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
            placeholder={`Filter ${label.toLowerCase()}...`}
            className="rounded-lg border border-border bg-bg px-3 py-1.5 text-sm"
          />
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-xs uppercase text-text-muted">
                {sortHeaders.map((c) => (
                  <th
                    key={c.key}
                    onClick={() => toggleSort(c.key)}
                    className="cursor-pointer select-none whitespace-nowrap px-4 py-2 hover:text-text"
                  >
                    {c.label}
                    {sort.key === c.key && (sort.order === "asc" ? " ▲" : " ▼")}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {tableRows.map((r) => (
                <tr key={r[nameKey]} className="hover:bg-surface-hover">
                  <td className="px-4 py-2">
                    {r[nameKey]}
                    {r.projects < NOISY_BELOW && (
                      <span className="ml-2 rounded bg-surface-hover px-1.5 py-0.5 text-[10px] text-text-muted">
                        small sample
                      </span>
                    )}
                  </td>
                  {columns.map((c) => (
                    <td key={c.key} className="px-4 py-2 text-text-muted">
                      {c.render ? c.render(r) : r[c.key]}
                    </td>
                  ))}
                </tr>
              ))}
              {tableRows.length === 0 && (
                <tr>
                  <td colSpan={sortHeaders.length} className="px-4 py-8 text-center text-text-muted">
                    No matches.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
        <p className="border-t border-border px-4 py-3 text-xs text-text-muted">
          Note: rows with fewer than {NOISY_BELOW} projects are noisy and should be read with caution.
        </p>
      </div>
    </div>
  );
}

const EMPTY_REASON_FILTERS = { ministry: "", sector: "", state: "" };

function ReasonsTab() {
  const navigate = useNavigate();
  const [filters, setFilters] = useState(EMPTY_REASON_FILTERS);
  const options = useApiData(getFilterOptions, []);
  const result = useApiData(
    () => getReasonAnalytics({ kind: "delay", ...filters }),
    [filters.ministry, filters.sector, filters.state]
  );
  const set = (key) => (e) => setFilters((f) => ({ ...f, [key]: e.target.value }));

  const rows = useMemo(
    () => [...(result.data ?? [])].sort((a, b) => b.delayed_projects - a.delayed_projects || b.projects - a.projects),
    [result.data]
  );
  const delayedTotal = rows.reduce((sum, r) => sum + r.delayed_projects, 0);
  const projectTotal = rows.reduce((sum, r) => sum + r.projects, 0);

  const openProjects = (category) => {
    const params = new URLSearchParams({ reason: category });
    Object.entries(filters).forEach(([k, v]) => v && params.set(k, v));
    navigate(`/projects?${params}`);
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end gap-3 rounded-xl border border-border bg-surface p-4 text-sm">
        {[
          ["ministry", "Ministry", options.data?.ministries],
          ["sector", "Sector", options.data?.sectors],
          ["state", "State", options.data?.states],
        ].map(([key, label, opts]) => (
          <label key={key} className="block">
            <span className="mb-1 block text-xs text-text-muted">{label}</span>
            <select
              value={filters[key]}
              onChange={set(key)}
              className="min-w-44 max-w-64 rounded-lg border border-border bg-bg px-3 py-2 text-text"
            >
              <option value="">All</option>
              {(opts ?? []).map((o) => (
                <option key={o} value={o}>
                  {o}
                </option>
              ))}
            </select>
          </label>
        ))}
        <button
          onClick={() => setFilters(EMPTY_REASON_FILTERS)}
          className="rounded-lg border border-border px-3 py-2 text-xs text-text-muted hover:bg-surface-hover"
        >
          Reset
        </button>
      </div>

      {result.loading && <LoadingState />}
      {result.error && <ErrorState error={result.error} onRetry={result.refetch} />}
      {result.data && (
        <div className="overflow-hidden rounded-xl border border-border bg-surface">
          <div className="border-b border-border p-4">
            <h2 className="text-sm font-semibold">Reasons for Project Delay</h2>
            <p className="mt-1 text-xs text-text-muted">
              {delayedTotal.toLocaleString("en-IN")} of {projectTotal.toLocaleString("en-IN")} projects are delayed. Each
              project carries one reported cause and the source it is attributed to. Click a reason to see its projects.
            </p>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="text-left text-xs uppercase text-text-muted">
                  <th className="px-4 py-2">Reason</th>
                  <th className="px-4 py-2 text-right">Delayed</th>
                  <th className="w-40 px-4 py-2">Share of delays</th>
                  <th className="px-4 py-2 text-right">Avg Reported Delay</th>
                  <th className="px-4 py-2 text-right">Also Over Cost</th>
                  <th className="px-4 py-2">Provenance</th>
                  <th className="px-4 py-2">Sources</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {rows.map((r) => {
                  const share = delayedTotal ? (r.delayed_projects / delayedTotal) * 100 : 0;
                  return (
                    <tr
                      key={r.category}
                      onClick={() => openProjects(r.category)}
                      className="cursor-pointer hover:bg-surface-hover"
                      title={r.example_reason}
                    >
                      <td className="px-4 py-2">
                        <div className="font-medium">{r.category}</div>
                        <div className="max-w-md truncate text-xs text-text-muted">{r.example_reason}</div>
                      </td>
                      <td className="px-4 py-2 text-right text-text-muted">
                        {r.delayed_projects.toLocaleString("en-IN")}
                        {r.projects !== r.delayed_projects && (
                          <span className="text-[11px]"> / {r.projects.toLocaleString("en-IN")}</span>
                        )}
                      </td>
                      <td className="px-4 py-2">
                        {r.delayed_projects > 0 ? (
                          <div className="flex items-center gap-2">
                            <div className="h-2 flex-1 rounded-full bg-surface-hover">
                              <div className="h-2 rounded-full bg-critical" style={{ width: `${Math.min(100, share)}%` }} />
                            </div>
                            <span className="w-10 text-right text-xs text-text-muted">{share.toFixed(0)}%</span>
                          </div>
                        ) : (
                          <span className="text-xs text-text-muted">not delayed</span>
                        )}
                      </td>
                      <td className="whitespace-nowrap px-4 py-2 text-right text-text-muted">
                        {r.average_reported_delay_months ? `${r.average_reported_delay_months} mo` : "—"}
                      </td>
                      <td className="px-4 py-2 text-right text-text-muted">{r.cost_overrun_projects.toLocaleString("en-IN")}</td>
                      <td className="whitespace-nowrap px-4 py-2 text-xs text-text-muted">
                        <ProvenanceCounts row={r} />
                      </td>
                      <td className="max-w-xs px-4 py-2 text-xs text-text-muted">
                        <div className="truncate" title={r.sources.join("\n")}>
                          {r.sources[0] ?? "—"}
                          {r.sources.length > 1 && ` +${r.sources.length - 1} more`}
                        </div>
                      </td>
                    </tr>
                  );
                })}
                {rows.length === 0 && (
                  <tr>
                    <td colSpan={7} className="px-4 py-8 text-center text-text-muted">
                      No projects match these filters.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
          <p className="border-t border-border px-4 py-3 text-xs text-text-muted">
            Verified = taken from official project records · Observed = stated in the MoSPI PAIMANA Flash Report · Inferred =
            real project, cause inferred from its PAIMANA metrics (verify with the implementing agency) · Synthetic =
            synthetic record with a modeled reason. Average delay excludes records with placeholder-date anomalies.
          </p>
        </div>
      )}
    </div>
  );
}
