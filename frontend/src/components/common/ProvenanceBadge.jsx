// How trustworthy a delay/cost reason is, from the provenance tag in the source data.
const PROVENANCE = {
  verified: {
    label: "Verified",
    className: "bg-accent-soft text-accent",
    note: "Taken from official project records (tariff orders, PSU briefings, ministry reviews).",
  },
  observed: {
    label: "Observed",
    className: "bg-low-soft text-low",
    note: "Reported in the MoSPI PAIMANA Flash Report.",
  },
  anomaly: {
    label: "Data anomaly",
    className: "bg-critical-soft text-critical",
    note: "Data-quality issue observed in the portal record; the actual delay is unverified.",
  },
  inferred: {
    label: "Inferred",
    className: "bg-medium-soft text-medium",
    note: "Real project; cause inferred from its PAIMANA metrics (start lag, progress gap, cost change), not recorded against the project.",
  },
  synthetic: {
    label: "Synthetic",
    className: "bg-surface-hover text-text-muted",
    note: "Synthetic project record; the reason is modeled.",
  },
  unknown: {
    label: "Unknown",
    className: "bg-surface-hover text-text-muted",
    note: "Provenance not stated.",
  },
};

export default function ProvenanceBadge({ provenance, title }) {
  if (!provenance) return null;
  const p = PROVENANCE[provenance] ?? PROVENANCE.unknown;
  return (
    <span
      title={title ?? p.note}
      className={`inline-block whitespace-nowrap rounded px-1.5 py-0.5 text-[10px] font-semibold uppercase ${p.className}`}
    >
      {p.label}
    </span>
  );
}

// Badge + count per provenance for an aggregated reason row.
export function ProvenanceCounts({ row }) {
  const parts = [
    ["verified", row.verified ?? 0],
    ["observed", row.observed],
    ["inferred", row.inferred],
    ["synthetic", row.synthetic],
  ].filter(([, n]) => n > 0);
  return (
    <div className="flex flex-wrap gap-1.5">
      {parts.map(([kind, n]) => (
        <span key={kind} className="inline-flex items-center gap-1">
          <ProvenanceBadge provenance={kind} />
          {n}
        </span>
      ))}
    </div>
  );
}
