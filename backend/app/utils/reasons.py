"""Delay / cost-overrun reasons and their sources.

data/projects_with_reason_and_source-v2.csv carries, per project:

  reason  A project-specific narrative with a delay part and a cost part, e.g.
          "Delay (8m): Pending NBWL clearance ... at Kadapa Airport (Andhra Pradesh), tracking 8 months
           behind ... . Cost escalated +34.7% (Rs 611.8 Cr to Rs 824.3 Cr) driven by <cost cause>."
          Other shapes: "Minor Delay (3m): ...", "No Delay - On schedule ...", "Schedule: Completed on
          schedule ...", "Data reporting anomaly: ...", "Cost overrun (+x%, ...): <cause>",
          "Cost revised down -x% (...) due to <saving>", "Within sanctioned cost (...)".
  source  The review portal / record the reason is attributed to, suffixed with a provenance tag.
          "<delay source> + Ministry RCE/Cost Review" means the cost part comes from the second source.

Provenance tags (v2, with v1 equivalents still accepted):
  [Verified - Official Record]           - cause taken from official project records (tariff orders,
                                           PSU briefings, ministry reviews)
  [Observed]                             - stated in the MoSPI PAIMANA Flash Report
  [Observed Anomaly]                     - data-quality issue observed in the portal record
  [Inferred from MoSPI PAIMANA Metrics]  - real project; cause inferred from its PAIMANA metrics
  [Inferred - Modeled Taxonomy]            (start lag, progress gap, cost change) - not a recorded cause
  [Synthetic Project Attribution] /      - synthetic project record; reason is modeled
  [Synthetic ...]

This module turns those strings into display-ready fields (delay / cost text, short cause phrases,
categories for grouping, delay / cost sources, provenance) so every screen labels a reason the same way.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

# --- delay causes --------------------------------------------------------------------------
# (keyword regex, short category). Evaluated on the delay part only; first match wins.
_DELAY_RULES: list[tuple[re.Pattern, str]] = [
    (re.compile(r"completed on schedule", re.I), "Completed on Schedule"),
    (re.compile(r"^no delay|on schedule", re.I), "On Schedule"),
    (re.compile(r"data reporting anomaly|placeholder date", re.I), "Data Anomaly (unverified)"),
    (re.compile(r"^minor (delay|schedule slippage)|minor schedule slippage|minor 1-3 month|marginal procedural", re.I),
     "Minor Slippage (1-3 months)"),
    (re.compile(r"court|\bNGT\b|judicial|arbitration|title-suit|litigation|stay order|legal and administrative stays?", re.I), "Litigation & Arbitration"),
    (re.compile(r"law[ -]and[ -]order|protest|blockade|agitation|R&R|rehabilitation|resettlement|Project Affected|\bPAF\b", re.I),
     "Law & Order / R&R"),
    (re.compile(r"forest|wildlife|\bNBWL\b|eco-sensitive|tree-felling|environmental|MoEFCC|afforestation|"
                r"\bCRZ\b|Coastal Regulation|biodiversity", re.I),
     "Forest & Environment Clearances"),
    (re.compile(r"\bland\b|land acquisition|right of way|\bRoW\b|LARR|encroachment|3D/3G", re.I),
     "Land Acquisition & RoW"),
    (re.compile(r"contractor|\bEPC\b|workforce|mobili[sz]ation|cure notice|re-tender|re-bidding|foreclosure|"
                r"joint-venture|insolvency|sub-contract", re.I), "Contractor Performance"),
    (re.compile(r"financial (tie-up|closure)|cash-flow|fund|budgetary|lender|working-capital", re.I), "Funding Constraints"),
    (re.compile(r"utilit|EHT power line|DISCOM|General Arrangement Drawing|\bGAD\b|traffic-block|inter-agency|"
                r"canal crossing|bridge-span", re.I), "Utility Shifting & Approvals"),
    (re.compile(r"scope|\bDPR\b|redesign|re-alignment|alignment revision|design modification|Revised Cost Estimate|\bRCE\b|PIB/EFC|supplementary work|"
                r"bill of quantities", re.I), "Scope Change & RCE Approval"),
    (re.compile(r"geolog|geotechnical|terrain|\brock\b|landslide|monsoon|rain|weather|cyclon|flood|subsurface|alluvial|"
                r"\bsoil\b|hilly|shear|winter|snow|seismic|Himalayan", re.I), "Geology, Terrain & Weather"),
    (re.compile(r"COVID|pandemic", re.I), "COVID-19 Disruption"),
    (re.compile(r"equipment|vendor|\bOEM\b|procurement|material shortage|supply bottleneck|structural steel|customs|Factory Acceptance|dispatch|import", re.I),
     "Equipment & Material Supply"),
    (re.compile(r"testing|commissioning|safety inspection|systems integration|punch-list|energi[sz]ation|"
                r"trial (run|synchroni[sz]ation)|last-mile|ancillary", re.I), "Testing & Commissioning"),
]
OTHER_CATEGORY = "Other"
NO_DELAY_CATEGORIES = {"On Schedule", "Completed on Schedule"}

# --- cost causes ----------------------------------------------------------------------------
_COST_RULES: list[tuple[re.Pattern, str]] = [
    (re.compile(r"terminat|re-tender|fresh-tender|re-award", re.I), "Re-tendering & Contract Termination"),
    (re.compile(r"circle rate|R&R|land compensation|solatium|LARR", re.I), "Land Compensation & R&R"),
    (re.compile(r"scope|alignment|capacity modification|technical standard|upgrade", re.I), "Scope Addition & Design Change"),
    (re.compile(r"Interest During Construction|\bIDC\b|overhead|financing charge|bank-guarantee|idle-machinery|"
                r"management cost", re.I), "Interest & Overheads from Time Overrun"),
    (re.compile(r"underestimat|Schedule of Rates|\bSoR\b|GST|statutory tax", re.I), "Estimate Revision (DPR / SoR / Tax)"),
    (re.compile(r"flood-protection|dewatering|geotechnical|slope|piling|rock-support|tunnel|stabili[sz]ation", re.I),
     "Geotechnical & Site Works"),
    (re.compile(r"import|\bOEM\b|foreign-exchange|freight|vendor specification|supply-chain", re.I),
     "Imported Equipment & Forex"),
    (re.compile(r"Price Variation|\bPVC\b|WPI|inflation|escalat|labou?r/fuel|material", re.I), "Price Escalation & Inflation"),
]
SAVINGS_CATEGORY = "Cost Savings"
NOT_ATTRIBUTED = "Not attributed"

# Cause-specific follow-up, appended to an alert's recommended review.
CATEGORY_ACTIONS = {
    "Land Acquisition & RoW": "Escalate pending land parcels and compensation disbursement with the State Revenue Department / District Collector.",
    "Forest & Environment Clearances": "Track the Stage-I/II forest and wildlife clearance status on PARIVESH and escalate with MoEFCC.",
    "Contractor Performance": "Review contractor mobilisation against the work programme; consider cure notice or re-tendering of lagging packages.",
    "Equipment & Material Supply": "Expedite critical equipment orders with vendors and review procurement lead times.",
    "Scope Change & RCE Approval": "Fast-track the Revised Cost Estimate (RCE) appraisal and freeze further scope changes.",
    "Geology, Terrain & Weather": "Re-plan the work calendar around the monsoon and review geotechnical mitigation.",
    "Testing & Commissioning": "Close out the punch-list and schedule the statutory inspection for commissioning.",
    "Utility Shifting & Approvals": "Convene an inter-agency meeting to clear pending utility shifting and drawing approvals.",
    "Litigation & Arbitration": "Review the case status with the ministry's legal cell and explore conciliation.",
    "Funding Constraints": "Confirm budget release, lender disbursement and state-share funding with the finance division.",
    "Law & Order / R&R": "Coordinate with the district administration on site security and R&R package delivery.",
    "COVID-19 Disruption": "Re-baseline the schedule for the pandemic backlog and confirm full workforce remobilisation.",
    "Minor Slippage (1-3 months)": "Monitor monthly; slippage is minor and procedural.",
    "Data Anomaly (unverified)": "Correct the placeholder dates in the PAIMANA portal record before acting on the delay.",
}

PROVENANCE_NOTES = {
    "verified": "Taken from official project records (tariff orders, PSU briefings, ministry reviews).",
    "observed": "Reported in the MoSPI PAIMANA Flash Report.",
    "anomaly": "Data-quality issue observed in the portal record; the actual delay is unverified.",
    "inferred": (
        "Real project; the cause is inferred from its PAIMANA metrics (start lag, progress gap, cost change) "
        "and sector, not a cause recorded against the project. Verify with the implementing agency."
    ),
    "synthetic": "Synthetic project record; the reason is modeled for demonstration.",
    "unknown": "Provenance not stated.",
}
PROVENANCE_LABELS = {
    "verified": "Verified",
    "observed": "Observed",
    "anomaly": "Observed anomaly",
    "inferred": "Inferred",
    "synthetic": "Synthetic",
    "unknown": "Unknown",
}

_SOURCE_TAG_RE = re.compile(r"^(.*?)\s*\[([^\]]+)\]\s*$")
# Where the cost part of a reason starts.
_COST_SPLIT_RE = re.compile(
    r"(?:(?<=[.)])\s+|^)(?=(?:Within sanctioned cost|Cost (?:escalated|increased|overrun|revised)))", re.I
)
_DELAY_PREFIX_RE = re.compile(r"^(?:(?:Minor )?Delay \((\d+)m\)|Schedule|No Delay)\s*[:\-]\s*", re.I)
# The generic cause phrase ends where the project-specific location / progress detail begins.
_CAUSE_END_RE = re.compile(
    r"\s+(?:at|in|along|across|near|within)\s+(?:the\s+)?(?=[A-Z0-9])"
    r"|\s+on\s+(?=Package|Phase|Section|Stretch|Lot)"
    r"|,\s*(?=(?:evidenced|tracking|with|leaving|compounded|now|awaiting))"
    r"|\s+\((?=\d|now\b|at\b|awaiting\b)"
)
_COST_CAUSE_RE = re.compile(
    r"(?:driven by|due to|primarily due to)\s+(.+?)\.?\s*$|Cost overrun\s*\([^)]*\)\s*:\s*(.+?)\.?\s*$", re.I
)


def clean_text(value: str | None) -> str:
    """Normalizes dashes/whitespace (the CSV uses an em dash in 'No Delay — ...')."""
    if not value:
        return ""
    return re.sub(r"\s+", " ", str(value).replace("—", "-").replace("–", "-")).strip()


def split_reason(reason: str | None) -> tuple[str, str]:
    """-> (delay part, cost part). The cost part is '' when the text has none (v1 data, on-schedule rows)."""
    text = clean_text(reason)
    match = _COST_SPLIT_RE.search(text)
    if not match or match.start() == 0:
        return text, ""
    return text[: match.start()].strip(), text[match.start():].strip()


def _first_sentence(text: str) -> str:
    return text.rstrip(".")


def delay_cause(delay_text: str) -> str:
    """'Delay (8m): Pending NBWL clearance at Kadapa Airport (...), ...' -> 'Pending NBWL clearance'."""
    body = _DELAY_PREFIX_RE.sub("", delay_text)
    cut = _CAUSE_END_RE.search(body)
    phrase = body[: cut.start()] if cut else body
    phrase = phrase.strip(" .,;")
    if phrase.count("(") > phrase.count(")"):
        phrase += ")"
    return phrase[:1].upper() + phrase[1:] if phrase else delay_text


def cost_cause(cost_text: str) -> str:
    match = _COST_CAUSE_RE.search(cost_text)
    if not match:
        return ""
    phrase = (match.group(1) or match.group(2) or "").strip(" .")
    return phrase[:1].upper() + phrase[1:]


def categorize(reason: str | None) -> str:
    """Delay-cause category of a reason (only the delay part is considered)."""
    delay_text, _ = split_reason(reason)
    if not delay_text:
        return OTHER_CATEGORY
    # Status prefixes (on schedule / minor / anomaly) decide on the full text; otherwise classify the
    # leading cause phrase first, so trailing boilerplate ("... held up by last-mile punch-list") and
    # secondary causes in long narratives don't override the primary cause.
    for pattern, category in _DELAY_RULES[:4]:
        if pattern.search(delay_text):
            return category
    for text in (delay_cause(delay_text), delay_text):
        # Narratives often list several causes; the one mentioned first is the primary one.
        hits = [
            (match.start(), order, category)
            for order, (pattern, category) in enumerate(_DELAY_RULES[4:])
            if (match := pattern.search(text))
        ]
        if hits:
            return min(hits)[2]
    return OTHER_CATEGORY


def categorize_cost(cost_text: str) -> str | None:
    if not cost_text:
        return None
    if re.match(r"within sanctioned cost", cost_text, re.I):
        return None
    if re.match(r"cost revised down", cost_text, re.I):
        return SAVINGS_CATEGORY
    cause = cost_cause(cost_text) or cost_text
    for pattern, category in _COST_RULES:
        if pattern.search(cause):
            return category
    return OTHER_CATEGORY


def parse_source(source: str | None) -> tuple[str, str]:
    """'Portal X [Inferred from MoSPI PAIMANA Metrics]' -> ('Portal X', 'inferred')."""
    text = clean_text(source)
    match = _SOURCE_TAG_RE.match(text)
    if not match:
        return text, "unknown"
    name, tag = match.group(1).strip(), match.group(2).lower()
    if "verified" in tag or "official" in tag:
        kind = "verified"
    elif "anomaly" in tag:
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


def split_source(source_name: str) -> tuple[str, str]:
    """'Delay portal + Ministry RCE/Cost Review' -> ('Delay portal', 'Ministry RCE/Cost Review')."""
    if " + " in source_name:
        delay_src, cost_src = source_name.split(" + ", 1)
        return delay_src.strip(), cost_src.strip()
    return source_name, source_name


@dataclass(frozen=True)
class ReasonInfo:
    delay_reason: str          # delay part of the narrative (full text)
    delay_cause: str           # short, generic cause phrase
    delay_category: str
    cost_reason: str           # cost part of the narrative (full text)
    cost_cause: str            # short cost-driver phrase ('' when none)
    cost_category: str | None  # None when within the original sanction
    cost_change: str           # "overrun" | "saving" | "none"
    source: str
    source_name: str
    delay_source: str
    cost_source: str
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
    delay_text, cost_text = split_reason(reason)
    delay_text = delay_text or "Reason not reported"
    category = categorize(reason)
    source_text = clean_text(source)
    source_name, provenance = parse_source(source)
    delay_src, cost_src = split_source(source_name or "Not stated")
    is_delayed = bool(delay_label) and category not in NO_DELAY_CATEGORIES
    has_overrun = bool(cost_overrun_label) or (reported_escalation_pct or 0) > 0
    cost_category = categorize_cost(cost_text)

    if cost_category == SAVINGS_CATEGORY and not has_overrun:
        cost_change = "saving"
    elif has_overrun:
        cost_change = "overrun"
    else:
        cost_change = "none"

    if cost_change == "overrun":
        if cost_text and cost_category not in (None, SAVINGS_CATEGORY):
            cost_reason = cost_text
        elif category not in NO_DELAY_CATEGORIES and not cost_text:
            # v1 data: a single cause per project, which also drove the cost revision.
            cost_reason, cost_category = delay_text, category
        else:
            cost_reason, cost_category = (
                "Cost revised upward; the source does not attribute a cause to this revision.",
                NOT_ATTRIBUTED,
            )
    elif cost_change == "saving":
        cost_reason = cost_text
    else:
        cost_reason = cost_text or "No cost overrun: revised cost is within the original sanction."
        cost_category = None

    return ReasonInfo(
        delay_reason=_first_sentence(delay_text),
        delay_cause=delay_cause(delay_text),
        delay_category=category,
        cost_reason=_first_sentence(cost_reason),
        cost_cause=cost_cause(cost_reason) if cost_change != "none" else "",
        cost_category=cost_category,
        cost_change=cost_change,
        source=source_text,
        source_name=source_name or "Not stated",
        delay_source=delay_src,
        cost_source=cost_src,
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
