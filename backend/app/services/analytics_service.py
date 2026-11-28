from __future__ import annotations

from collections import Counter, defaultdict
from typing import Literal

from sqlalchemy import case, extract, func
from sqlalchemy.orm import Session

from app.database.models import Project, ProjectPrediction
from app.database.schemas import (
    CostAnalytics,
    CostExposureProject,
    CostSectorBreakdown,
    MinistryAnalytics,
    ReasonAnalytics,
    SectorAnalytics,
    StateAnalytics,
)
from app.utils import reasons as reason_utils

TOP_EXPOSURE_LIMIT = 10
HIGH_RISK_LEVELS = ("critical", "high")


def _high_risk_share():
    """SQL average of 1/0 for critical-or-high, expressed as a percentage."""
    return func.avg(case((ProjectPrediction.risk_level.in_(HIGH_RISK_LEVELS), 100.0), else_=0.0))


def _joined(db: Session, *columns):
    return (
        db.query(*columns)
        .select_from(Project)
        .join(ProjectPrediction, Project.project_id == ProjectPrediction.project_id)
    )


def _top_delay_reasons(db: Session, group_column) -> dict[str, tuple[str, float]]:
    """{group: (most common delay cause among its delayed projects, share %)}."""
    rows = db.query(
        group_column, Project.delay_reason, Project.reason_source, Project.delay_label,
        Project.cost_overrun_label, Project.reported_escalation_pct,
    ).all()
    counts: dict[str, Counter] = defaultdict(Counter)
    for group, reason, source, delay_label, overrun_label, escalation in rows:
        if not reason:
            continue
        info = reason_utils.build(reason, source, delay_label, overrun_label, escalation)
        if info.is_delayed:
            counts[group][info.delay_category] += 1
    result = {}
    for group, counter in counts.items():
        category, n = counter.most_common(1)[0]
        result[group] = (category, round(n / sum(counter.values()) * 100, 1))
    return result


def get_ministries(db: Session) -> list[MinistryAnalytics]:
    rows = (
        _joined(
            db,
            Project.ministry,
            func.count(),
            func.avg(ProjectPrediction.risk_score),
            _high_risk_share(),
            func.avg(ProjectPrediction.predicted_delay_months),
            func.avg(ProjectPrediction.expected_escalation_pct),
        )
        .group_by(Project.ministry)
        .order_by(func.avg(ProjectPrediction.risk_score).desc())
        .all()
    )
    top = _top_delay_reasons(db, Project.ministry)
    return [
        MinistryAnalytics(
            ministry=ministry,
            projects=count,
            average_risk=round(avg_risk, 1),
            high_risk_percentage=round(high_share, 1),
            average_delay_months=round(avg_delay, 1),
            cost_escalation_percentage=round(avg_esc, 1),
            top_delay_reason=top.get(ministry, (None, None))[0],
            top_delay_reason_share=top.get(ministry, (None, None))[1],
        )
        for ministry, count, avg_risk, high_share, avg_delay, avg_esc in rows
    ]


def get_sectors(db: Session) -> list[SectorAnalytics]:
    rows = (
        _joined(db, Project.sector, func.count(), func.avg(ProjectPrediction.risk_score), _high_risk_share())
        .group_by(Project.sector)
        .order_by(func.avg(ProjectPrediction.risk_score).desc())
        .all()
    )
    top = _top_delay_reasons(db, Project.sector)
    return [
        SectorAnalytics(
            sector=sector,
            projects=count,
            average_risk=round(avg_risk, 1),
            high_risk_percentage=round(high_share, 1),
            top_delay_reason=top.get(sector, (None, None))[0],
            top_delay_reason_share=top.get(sector, (None, None))[1],
        )
        for sector, count, avg_risk, high_share in rows
    ]


def get_states(db: Session) -> list[StateAnalytics]:
    rows = (
        _joined(
            db,
            Project.state,
            func.count(),
            func.avg(ProjectPrediction.risk_score),
            func.sum(case((ProjectPrediction.risk_level == "critical", 1), else_=0)),
        )
        .group_by(Project.state)
        .order_by(func.avg(ProjectPrediction.risk_score).desc())
        .all()
    )
    return [
        StateAnalytics(state=state, projects=count, average_risk=round(avg_risk, 1), critical_projects=int(critical or 0))
        for state, count, avg_risk, critical in rows
    ]


def _filters(sector: str | None, ministry: str | None, year: int | None, state: str | None = None) -> list:
    filters = []
    if sector:
        filters.append(Project.sector == sector)
    if ministry:
        filters.append(Project.ministry == ministry)
    if state:
        filters.append(Project.state == state)
    if year:
        filters.append(extract("year", Project.start_date) == year)
    return filters


def get_reasons(
    db: Session,
    kind: Literal["delay", "cost"] = "delay",
    sector: str | None = None,
    ministry: str | None = None,
    year: int | None = None,
    state: str | None = None,
) -> list[ReasonAnalytics]:
    """Aggregates projects by cause.

    kind="delay": every project, grouped by its delay cause (incl. on-schedule).
    kind="cost":  only projects whose cost was revised upward, grouped by the
                  cause of that revision ("Not attributed" when the source gives none).
    """
    rows = db.query(Project).filter(*_filters(sector, ministry, year, state)).all()
    groups: dict[str, dict] = {}
    for project in rows:
        if not project.delay_reason:
            continue
        info = reason_utils.build_for_project(project)
        if kind == "cost":
            if not info.has_cost_overrun:
                continue
            category = info.cost_category or reason_utils.NOT_ATTRIBUTED
            example = info.cost_cause or info.cost_reason
            source = info.cost_source
        else:
            category, example, source = info.delay_category, info.delay_cause, info.delay_source
        g = groups.setdefault(
            category,
            {"examples": Counter(), "projects": 0, "delayed": 0, "delay_months": [], "overrun": 0,
             "escalation": 0.0, "verified": 0, "observed": 0, "inferred": 0, "synthetic": 0, "sources": Counter()},
        )
        g["examples"][example] += 1
        g["projects"] += 1
        if info.is_delayed:
            g["delayed"] += 1
            # Anomaly rows carry placeholder dates (delays of 1000+ months) - keep them out of averages.
            if project.reported_delay_months is not None and info.provenance != "anomaly":
                g["delay_months"].append(project.reported_delay_months)
        if info.has_cost_overrun:
            g["overrun"] += 1
            g["escalation"] += max(0.0, project.current_cost_crore - project.original_cost_crore)
        if info.provenance == "verified":
            g["verified"] += 1
        elif info.provenance in ("observed", "anomaly"):
            g["observed"] += 1
        elif info.provenance == "inferred":
            g["inferred"] += 1
        elif info.provenance == "synthetic":
            g["synthetic"] += 1
        g["sources"][source] += 1

    result = [
        ReasonAnalytics(
            category=category,
            example_reason=g["examples"].most_common(1)[0][0],
            projects=g["projects"],
            delayed_projects=g["delayed"],
            average_reported_delay_months=(
                round(sum(g["delay_months"]) / len(g["delay_months"]), 1) if g["delay_months"] else 0.0
            ),
            cost_overrun_projects=g["overrun"],
            cost_escalation_crore=round(g["escalation"], 1),
            verified=g["verified"],
            observed=g["observed"],
            inferred=g["inferred"],
            synthetic=g["synthetic"],
            sources=[name for name, _ in g["sources"].most_common(3)],
        )
        for category, g in groups.items()
    ]
    key = (lambda r: r.cost_escalation_crore) if kind == "cost" else (lambda r: r.projects)
    return sorted(result, key=key, reverse=True)


def get_cost(db: Session, sector: str | None, ministry: str | None, year: int | None) -> CostAnalytics:
    filters = _filters(sector, ministry, year)

    totals = (
        _joined(
            db,
            func.coalesce(func.sum(Project.original_cost_crore), 0.0),
            func.coalesce(func.sum(Project.current_cost_crore), 0.0),
            func.coalesce(func.sum(Project.expenditure_crore), 0.0),
            func.coalesce(func.sum(ProjectPrediction.predicted_final_cost_crore), 0.0),
            # Realized escalation: revised (current) cost against the original sanction.
            func.coalesce(
                func.avg((Project.current_cost_crore - Project.original_cost_crore) / Project.original_cost_crore * 100),
                0.0,
            ),
            func.coalesce(func.sum(case((Project.current_cost_crore > Project.original_cost_crore, 1), else_=0)), 0),
        )
        .filter(*filters)
        .one()
    )
    original, current, spent, predicted, avg_esc, with_esc = totals

    by_sector = (
        _joined(
            db,
            Project.sector,
            func.sum(Project.original_cost_crore),
            func.sum(Project.current_cost_crore),
            func.sum(ProjectPrediction.predicted_final_cost_crore),
        )
        .filter(*filters)
        .group_by(Project.sector)
        .order_by(func.sum(ProjectPrediction.predicted_final_cost_crore).desc())
        .all()
    )

    exposure_rows = (
        _joined(db, Project, ProjectPrediction)
        .filter(*filters)
        .order_by(ProjectPrediction.additional_exposure_crore.desc())
        .limit(TOP_EXPOSURE_LIMIT)
        .all()
    )

    return CostAnalytics(
        total_original_cost_crore=round(original, 1),
        total_current_cost_crore=round(current, 1),
        total_expenditure_crore=round(spent, 1),
        total_predicted_final_cost_crore=round(predicted, 1),
        average_escalation_percentage=round(avg_esc, 1),
        projects_with_escalation=int(with_esc),
        by_sector=[
            CostSectorBreakdown(
                sector=name,
                original_cost_crore=round(o, 1),
                current_cost_crore=round(c, 1),
                predicted_final_cost_crore=round(p, 1),
            )
            for name, o, c, p in by_sector
        ],
        top_exposure_projects=[_exposure_row(project, prediction) for project, prediction in exposure_rows],
        by_reason=get_reasons(db, "cost", sector, ministry, year),
    )


def _exposure_row(project: Project, prediction: ProjectPrediction) -> CostExposureProject:
    info = reason_utils.build_for_project(project) if project.delay_reason else None
    # Forecast exposure is driven by the project's delay risk, so when its cost
    # hasn't been revised yet the delay cause is the relevant explanation.
    if info is None:
        cost_reason = cost_category = None
    elif info.has_cost_overrun:
        cost_reason, cost_category = info.cost_cause or info.cost_reason, info.cost_category
    else:
        cost_reason, cost_category = info.delay_cause, info.delay_category
    return CostExposureProject(
        project_id=project.project_id,
        project_name=project.project_name,
        sector=project.sector,
        ministry=project.ministry,
        current_cost_crore=project.current_cost_crore,
        predicted_final_cost_crore=prediction.predicted_final_cost_crore,
        additional_exposure_crore=prediction.additional_exposure_crore,
        expected_escalation_percentage=prediction.expected_escalation_pct,
        cost_reason=cost_reason,
        cost_category=cost_category,
        reason_source=(info.cost_source if info.has_cost_overrun else info.delay_source) if info else None,
        reason_provenance=info.provenance if info else None,
    )
