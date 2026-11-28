"""Delay / cost-overrun reasons and their sources.

data/projects_with_reason_and_source.csv carries, per project, a free-text
`reason` (the cause of schedule slippage / cost revision) and a `source` naming
the review portal or report the reason is attributed to, suffixed with a
provenance tag in square brackets:

    [Observed]                     - stated in the MoSPI PAIMANA Flash Report
    [Observed Anomaly]             - a data-quality issue observed in the portal record
    [Inferred - Modeled Taxonomy]  - real project, cause assigned from a modeled
                                     cause taxonomy (sector + delay pattern), not a
                                     cause recorded against the project
    [Synthetic - Modeled Taxonomy] / [Synthetic]
                                   - synthetic project record, reason is modeled

This module turns those raw strings into display-ready fields: a short cause
category (for grouping/charting), the cost-side reason, and a parsed
source name + provenance, so every screen labels a reason the same way.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

# (keyword regex, short category). First match wins, so order matters.
_CATEGORY_RULES: list[tuple[re.Pattern, str]] = [
    (re.compile(r"completed on schedule", re.I), "Completed on Schedule"),
    (re.compile(r"no delay", re.I), "On Schedule"),
    (re.compile(r"data reporting anomaly|placeholder date", re.I), "Data Anomaly (unverified)"),
    (re.compile(r"minor schedule slippage", re.I), "Minor Slippage (1-3 months)"),
    (re.compile(r"land acquisition|right of way", re.I), "Land Acquisition & RoW"),
    # Before "contractor": "... and contractor arbitration disputes" is litigation.
    (re.compile(r"court|NGT|judicial|arbitration", re.I), "Litigation & Arbitration"),
    (re.compile(r"forest|environmental clearance|wildlife", re.I), "Forest & Environment Clearances"),
    (re.compile(r"contractor|EPC|re-tendering", re.I), "Contractor Performance"),
    (re.compile(r"equipment supply|vendor procurement|material shortage", re.I), "Equipment & Material Supply"),
    (re.compile(r"scope|design modification|Revised Cost Estimate", re.I), "Scope Change & RCE Approval"),
    (re.compile(r"geolog|terrain|landslide|monsoon|weather", re.I), "Geology, Terrain & Weather"),
    (re.compile(r"testing|commissioning|energization|trial synchronization", re.I), "Testing & Commissioning"),
    (re.compile(r"utility shifting|inter-agency", re.I), "Utility Shifting & Approvals"),
    (re.compile(r"financial tie-up|budgetary|funding", re.I), "Funding Constraints"),
    (re.compile(r"law and order|agitation|Rehabilitation", re.I), "Law & Order / R&R"),
]
OTHER_CATEGORY = "Other"
NO_DELAY_CATEGORIES = {"On Schedule", "Completed on Schedule"}

# Cause-specific follow-up, appended to an alert's recommended review.
CATEGORY_ACTIONS = {
    "Land Acquisition & RoW": "Escalate pending land parcels and compensation disbursement with the State Revenue Department / District Collector.",
    "Forest & Environment Clearances": "Track the Stage-I/II forest and environmental clearance status on PARIVESH and escalate with MoEFCC.",
    "Contractor Performance": "Review contractor mobilisation against the work programme; consider cure notice or re-tendering of lagging packages.",
    "Equipment & Material Supply": "Expedite critical equipment orders with vendors and review procurement lead times.",
    "Scope Change & RCE Approval": "Fast-track the Revised Cost Estimate (RCE) appraisal and freeze further scope changes.",
    "Geology, Terrain & Weather": "Re-plan the work calendar around the monsoon and review geotechnical mitigation.",
    "Testing & Commissioning": "Close out the punch-list and schedule the statutory inspection for commissioning.",
    "Utility Shifting & Approvals": "Convene an inter-agency meeting to clear pending utility shifting and drawing approvals.",
    "Litigation & Arbitration": "Review the case status with the ministry's legal cell and explore conciliation.",
    "Funding Constraints": "Confirm budget release and state-share funding with the finance division.",
    "Law & Order / R&R": "Coordinate with the district administration on site security and R&R package delivery.",
    "Minor Slippage (1-3 months)": "Monitor monthly; slippage is minor and procedural.",
    "Data Anomaly (unverified)": "Correct the placeholder dates in the PAIMANA portal record before acting on the delay.",
}

PROVENANCE_NOTES = {
    "observed": "Reported in the MoSPI PAIMANA Flash Report.",
    "anomaly": "Data-quality issue observed in the portal record; the actual delay is unverified.",
    "inferred": (
        "Real project; the cause is inferred from a modeled cause taxonomy for its sector and delay "
        "pattern, not a cause recorded against this project. Verify with the implementing agency."
    ),
    "synthetic": "Synthetic project record; the reason is modeled for demonstration.",
    "unknown": "Provenance not stated.",
}
PROVENANCE_LABELS = {
    "observed": "Observed",
    "anomaly": "Observed anomaly",
    "inferred": "Inferred",
    "synthetic": "Synthetic",
    "unknown": "Unknown",
}

_SOURCE_TAG_RE = re.compile(r"^(.*?)\s*\[([^\]]+)\]\s*$")


def clean_text(value: str | None) -> str:
    """Normalizes dashes/whitespace (the CSV uses an em dash in 'No Delay — ...')."""
    if not value:
        return ""
    return re.sub(r"\s+", " ", str(value).replace("—", "-").replace("–", "-")).strip()


def categorize(reason: str | None) -> str:
    text = clean_text(reason)
    if not text:
        return OTHER_CATEGORY
    for pattern, category in _CATEGORY_RULES:
        if pattern.search(text):
            return category
    return OTHER_CATEGORY


def parse_source(source: str | None) -> tuple[str, str]:
    """'Portal X [Inferred - Modeled Taxonomy]' -> ('Portal X', 'inferred')."""
    text = clean_text(source)
    match = _SOURCE_TAG_RE.match(text)
    if not match:
        return text, "unknown"
    name, tag = match.group(1).strip(), match.group(2).lower()
    if "anomaly" in tag:
        kind = "anomaly"
    elif "observed" in tag:
        kind = "observed"
    elif "inferred" in tag:
        kind = "inferred"
    elif "synthetic" in tag:
        kind = "synthetic"
    else:
        kind = "unknown"
    return name, kind


@dataclass(frozen=True)
class ReasonInfo:
    delay_reason: str
    delay_category: str
    cost_reason: str
    cost_category: str | None
    source: str
    source_name: str
    provenance: str
    provenance_label: str
    provenance_note: str
    is_delayed: bool
    has_cost_overrun: bool


def build(
    reason: str | None,
    source: str | None,
    delay_label: int | None,
    cost_overrun_label: int | None,
    reported_escalation_pct: float | None,
) -> ReasonInfo:
    delay_reason = clean_text(reason) or "Reason not reported"
    category = categorize(reason)
    source_text = clean_text(source)
    source_name, provenance = parse_source(source)
    is_delayed = bool(delay_label) and category not in NO_DELAY_CATEGORIES
    has_overrun = bool(cost_overrun_label) or (reported_escalation_pct or 0) > 0

    # The dataset has one cause per project. When the project's cost was revised,
    # a delay cause is also the recorded driver of that revision (time overrun
    # -> price escalation, scope change -> RCE). On-schedule projects whose cost
    # was still revised have no cause in the source, so say so plainly rather
    # than invent one.
    if not has_overrun:
        cost_reason, cost_category = "No cost overrun: revised cost is within the original sanction.", None
    elif category in NO_DELAY_CATEGORIES:
        cost_reason, cost_category = (
            "Cost revised without a recorded delay; the source does not attribute a cause to this revision.",
            "Not attributed",
        )
    else:
        cost_reason, cost_category = delay_reason, category

    return ReasonInfo(
        delay_reason=delay_reason,
        delay_category=category,
        cost_reason=cost_reason,
        cost_category=cost_category,
        source=source_text,
        source_name=source_name or "Not stated",
        provenance=provenance,
        provenance_label=PROVENANCE_LABELS[provenance],
        provenance_note=PROVENANCE_NOTES[provenance],
        is_delayed=is_delayed,
        has_cost_overrun=has_overrun,
    )


def build_for_project(project) -> ReasonInfo:
    """Convenience wrapper over a models.Project row."""
    return build(
        project.delay_reason,
        project.reason_source,
        project.delay_label,
        project.cost_overrun_label,
        project.reported_escalation_pct,
    )
