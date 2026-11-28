import ProvenanceBadge from "../common/ProvenanceBadge";

// "Why is this project delayed / over cost?" - the reported cause, its source and how reliable it is.
export default function ReasonCard({ reasons }) {
  if (!reasons) {
    return (
      <div className="rounded-xl border border-border bg-surface p-5">
        <h2 className="text-sm font-semibold">Reason for Delay &amp; Cost Overrun</h2>
        <p className="mt-2 text-sm text-text-muted">No reason has been reported for this project.</p>
      </div>
    );
  }

  const r = reasons;
  return (
    <div className="rounded-xl border border-border bg-surface p-5">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-sm font-semibold">Reason for Delay &amp; Cost Overrun</h2>
        <ProvenanceBadge provenance={r.provenance} />
      </div>

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <ReasonBlock
          title="Time delay"
          tone={r.is_delayed ? "critical" : "low"}
          status={
            r.is_delayed
              ? r.reported_delay_months != null
                ? `Delayed by ${r.reported_delay_months} months (reported)`
                : "Delayed"
              : "No reported delay"
          }
          category={r.delay_category}
          reason={r.delay_reason}
        />
        <ReasonBlock
          title="Cost overrun"
          tone={r.has_cost_overrun ? "high" : "low"}
          status={
            r.has_cost_overrun
              ? r.reported_escalation_percentage
                ? `Cost revised +${r.reported_escalation_percentage}% over original sanction`
                : "Cost revised upward"
              : "Within original sanction"
          }
          category={r.cost_category}
          reason={r.cost_reason}
        />
      </div>

      <div className="mt-4 rounded-lg bg-surface-hover/60 p-3 text-xs">
        <div className="text-text-muted">Source</div>
        <div className="mt-0.5 font-medium text-text">{r.source_name}</div>
        <div className="mt-1 text-text-muted">
          <span className="font-semibold">{r.provenance_label}:</span> {r.provenance_note}
        </div>
      </div>
    </div>
  );
}

const TONES = {
  critical: "border-l-critical",
  high: "border-l-high",
  low: "border-l-low",
};

function ReasonBlock({ title, tone, status, category, reason }) {
  return (
    <div className={`rounded-lg border border-border border-l-4 ${TONES[tone]} p-3`}>
      <div className="text-xs uppercase text-text-muted">{title}</div>
      <div className="mt-0.5 text-sm font-semibold">{status}</div>
      {category && (
        <div className="mt-2 inline-block rounded bg-surface-hover px-2 py-0.5 text-[11px] text-text-muted">{category}</div>
      )}
      <p className="mt-2 text-sm leading-relaxed">{reason}</p>
    </div>
  );
}
