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
  const esc = r.reported_escalation_percentage;
  const costStatus = {
    overrun: esc ? `Cost revised +${esc}% over original sanction` : "Cost revised upward",
    saving: esc ? `Cost revised down ${esc}%` : "Cost revised down",
    none: "Within original sanction",
  }[r.cost_change];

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
              : r.delay_category.startsWith("Minor")
                ? `Minor slippage${r.reported_delay_months ? ` (${r.reported_delay_months} months)` : ""}`
                : "No reported delay"
          }
          category={r.delay_category}
          cause={r.is_delayed || r.delay_category.startsWith("Minor") ? r.delay_cause : null}
          detail={r.delay_reason}
          source={r.delay_source}
        />
        <ReasonBlock
          title={r.cost_change === "saving" ? "Cost change" : "Cost overrun"}
          tone={r.cost_change === "overrun" ? "high" : "low"}
          status={costStatus}
          category={r.cost_category}
          cause={r.cost_cause || null}
          detail={r.cost_reason}
          source={r.cost_source}
        />
      </div>

      <p className="mt-4 rounded-lg bg-surface-hover/60 p-3 text-xs text-text-muted">
        <span className="font-semibold">{r.provenance_label}:</span> {r.provenance_note}
      </p>
    </div>
  );
}

const TONES = {
  critical: "border-l-critical",
  high: "border-l-high",
  low: "border-l-low",
};

function ReasonBlock({ title, tone, status, category, cause, detail, source }) {
  return (
    <div className={`flex flex-col rounded-lg border border-border border-l-4 ${TONES[tone]} p-3`}>
      <div className="text-xs uppercase text-text-muted">{title}</div>
      <div className="mt-0.5 text-sm font-semibold">{status}</div>
      {category && (
        <div className="mt-2 self-start rounded bg-surface-hover px-2 py-0.5 text-[11px] text-text-muted">{category}</div>
      )}
      {cause && <p className="mt-2 text-sm font-medium leading-relaxed">{cause}</p>}
      <p className="mt-1 text-xs leading-relaxed text-text-muted">{detail}</p>
      <div className="mt-auto pt-3 text-[11px] text-text-muted">
        Source: <span className="font-medium text-text">{source}</span>
      </div>
    </div>
  );
}
