from __future__ import annotations

import html
import re
from datetime import datetime, timezone
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .api_utils import build_fusion_records
from .config import get_settings
from .models import (
    BenchmarkRun,
    ClassificationResult,
    Competitor,
    Dataset,
    Event,
    Experiment,
    Observation,
    Sensor,
    SimulationRun,
    Station,
)
from .science_service import classification_payload, evidence_payload, fuse_event


def _safe_filename(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_.-]+", "_", value).strip("_")
    return cleaned[:80] or "report"


def _styles():
    styles = getSampleStyleSheet()
    styles.add(
        ParagraphStyle(
            name="SmallMono",
            parent=styles["Code"],
            fontName="Courier",
            fontSize=7,
            leading=9,
            textColor=colors.HexColor("#334155"),
        )
    )
    styles.add(
        ParagraphStyle(
            name="Caveat",
            parent=styles["BodyText"],
            fontSize=8,
            leading=11,
            textColor=colors.HexColor("#7c2d12"),
            backColor=colors.HexColor("#fff7ed"),
            borderColor=colors.HexColor("#fdba74"),
            borderWidth=0.5,
            borderPadding=5,
            spaceBefore=6,
            spaceAfter=8,
        )
    )
    return styles


def _p(value, style) -> Paragraph:
    return Paragraph(html.escape("" if value is None else str(value)).replace("\n", "<br/>"), style)


def _table(rows, styles, widths=None):
    if not rows:
        return None
    data = [[_p(cell, styles["BodyText"]) for cell in row] for row in rows]
    table = Table(data, colWidths=widths, repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, 0), 8),
                ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#cbd5e1")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
                ("LEFTPADDING", (0, 0), (-1, -1), 4),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ]
        )
    )
    return table


def generate_event_report(db: Session, event: Event, title: str) -> Path:
    settings = get_settings()
    reports_dir = settings.data_dir / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path = reports_dir / f"{_safe_filename(event.event_code)}_{timestamp}.pdf"
    styles = _styles()

    observations = db.scalars(select(Observation).where(Observation.event_id == event.id).order_by(Observation.observed_at)).all()
    classification = classification_payload(db, event.id)
    evidence = evidence_payload(db, event.id)
    try:
        fusion = fuse_event(db, event, include_ablation=False)
    except Exception:
        fusion = None

    doc = SimpleDocTemplate(
        str(path),
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
        title=title,
        author="SKYQUAKE X",
        subject=event.event_code,
    )
    story = []
    story.append(Paragraph("SKYQUAKE X — Event Evidence Passport", styles["Title"]))
    story.append(Paragraph(html.escape(title), styles["Heading2"]))
    story.append(
        Paragraph(
            f"Generated {datetime.now(timezone.utc).isoformat()} · Event code <b>{html.escape(event.event_code)}</b> · "
            f"<b>{'SYNTHETIC' if event.is_synthetic else 'REAL'}</b> record",
            styles["BodyText"],
        )
    )
    story.append(Spacer(1, 6))
    story.append(
        Paragraph(
            "This report is a research decision aid, not an authoritative event bulletin. "
            "Classification labels mean 'compatible with', not confirmed physical origin.",
            styles["Caveat"],
        )
    )

    story.append(Paragraph("1. Event overview", styles["Heading2"]))
    overview = [
        ["Field", "Value"],
        ["Title", event.title],
        ["Event type", event.event_type],
        ["Status", event.status],
        ["Origin time (UTC)", event.origin_time.isoformat()],
        ["Latitude / longitude", f"{event.latitude} / {event.longitude}"],
        ["Altitude (km)", event.altitude_km],
        ["Depth (km)", event.depth_km],
        ["Energy (J)", f"{event.energy_joules:.4g}" if event.energy_joules else None],
        ["Magnitude", event.magnitude],
        ["Review status", event.review_status],
        ["Detection score", f"{event.detection_score:.4f} (uncalibrated)"],
        ["Data quality", f"{event.data_quality:.2f} / 100"],
        ["Uncertainty", f"{event.uncertainty:.4f}"],
        ["Source", event.source],
        ["Source URL", event.source_url],
    ]
    table = _table(overview, styles, widths=[48 * mm, 126 * mm])
    if table:
        story.append(table)
    story.append(Paragraph(html.escape(event.summary or ""), styles["BodyText"]))

    story.append(Paragraph("2. Provenance and data limitations", styles["Heading2"]))
    provenance = event.provenance or {}
    provenance_rows = [["Key", "Value"]]
    for key, value in provenance.items():
        provenance_rows.append([str(key), str(value)[:800]])
    table = _table(provenance_rows, styles, widths=[55 * mm, 119 * mm])
    if table:
        story.append(table)
    story.append(
        Paragraph(
            "Real curated summary-table events intentionally have no substituted synthetic waveform. "
            "Synthetic records are generated by SKYQUAKE and are explicitly labeled throughout this report.",
            styles["Caveat"],
        )
    )

    story.append(Paragraph("3. Observations", styles["Heading2"]))
    if observations:
        rows = [["UID", "Modality", "Station", "Observed (UTC)", "SNR (dB)", "Quality", "Synthetic"]]
        for obs in observations:
            station = db.get(Station, obs.station_id) if obs.station_id else None
            rows.append(
                [
                    obs.observation_uid,
                    obs.modality,
                    station.station_code if station else "-",
                    obs.observed_at.isoformat(),
                    f"{obs.snr_db:.2f}",
                    f"{obs.quality_score:.1f}",
                    "YES" if obs.is_synthetic else "NO",
                ]
            )
        table = _table(rows, styles, widths=[45 * mm, 22 * mm, 22 * mm, 42 * mm, 18 * mm, 16 * mm, 18 * mm])
        if table:
            story.append(table)
        story.append(Spacer(1, 4))
        story.append(
            Paragraph(
                f"{len(observations)} observation record(s); "
                f"{sum(1 for o in observations if o.is_synthetic)} synthetic, "
                f"{sum(1 for o in observations if not o.is_synthetic)} real.",
                styles["BodyText"],
            )
        )
    else:
        story.append(Paragraph("No observations are linked to this event. This is not evidence of absence.", styles["BodyText"]))

    story.append(Paragraph("4. Latest classification", styles["Heading2"]))
    if classification:
        rows = [
            ["Field", "Value"],
            ["Label", classification["label"]],
            ["Raw top hypothesis", (classification.get("explanations") or {}).get("raw_top_label")],
            ["Confidence", f"{classification['confidence']:.4f}"],
            ["Uncertainty", f"{classification['uncertainty']:.4f}"],
            ["Evidence completeness", f"{classification['evidence_completeness']:.3f}"],
            ["Model version", classification["model_version"]],
            ["Created", classification["created_at"]],
        ]
        table = _table(rows, styles, widths=[55 * mm, 119 * mm])
        if table:
            story.append(table)
        story.append(Paragraph("Hypothesis probabilities (expert-rule weights, not calibrated posteriors):", styles["BodyText"]))
        prob_rows = [["Hypothesis", "Weight"]] + [[k, f"{v:.4f}"] for k, v in (classification.get("probabilities") or {}).items()]
        table = _table(prob_rows, styles, widths=[100 * mm, 30 * mm])
        if table:
            story.append(table)
        reasons = (classification.get("explanations") or {}).get("review_reasons") or []
        for reason in reasons:
            story.append(Paragraph(f"• {html.escape(str(reason))}", styles["BodyText"]))
    else:
        story.append(Paragraph("No stored classification is available. Use the fusion endpoint to compute one.", styles["BodyText"]))

    if fusion:
        story.append(Paragraph("5. Live cross-check", styles["Heading2"]))
        clf = fusion["classification"]
        rows = [
            ["Field", "Value"],
            ["Live label", clf["label"]],
            ["Live confidence", f"{clf['confidence']:.4f}"],
            ["Detection score", f"{fusion['detection']['detection_score']:.4f}"],
            ["Modalities present", ", ".join(fusion["modalities_present"]) or "none"],
            ["Conflicts", str(len(fusion["conflicts"]))],
        ]
        table = _table(rows, styles, widths=[55 * mm, 119 * mm])
        if table:
            story.append(table)

    story.append(Paragraph("6. Evidence ledger", styles["Heading2"]))
    if evidence:
        rows = [["Hypothesis", "Direction", "Weight", "Explanation"]]
        for item in evidence:
            rows.append([item["hypothesis"], item["direction"], f"{item['weight']:.4f}", item["explanation"]])
        table = _table(rows, styles, widths=[33 * mm, 20 * mm, 17 * mm, 104 * mm])
        if table:
            story.append(table)
    else:
        story.append(Paragraph("No stored evidence ledger entries are available.", styles["BodyText"]))

    story.append(PageBreak())
    story.append(Paragraph("7. Scientific caveats", styles["Heading2"]))
    caveats = [
        "The evidence-fusion engine is a transparent expert-rule heuristic; its probabilities are not calibrated.",
        "Detection scores are uncalibrated and must not be interpreted as probabilities of a meteor.",
        "Infrasound is not unique to meteors; storms, volcanoes, explosions and industry also emit low-frequency signals.",
        "Seismic and magnetic signals can have non-meteor origins; coincidence is not causation.",
        "Raw data archives for the curated Zenodo dataset are not bundled with this report.",
        "This report must not be used as an operational warning or authoritative event confirmation.",
    ]
    for caveat in caveats:
        story.append(Paragraph(f"• {html.escape(caveat)}", styles["BodyText"]))
    story.append(Spacer(1, 8))
    story.append(Paragraph("Signature / review", styles["Heading2"]))
    story.append(Paragraph("Reviewer: ______________________________    Date: ________________", styles["BodyText"]))
    story.append(Spacer(1, 20))
    story.append(Paragraph("Generated by SKYQUAKE X — local scientific research platform.", styles["SmallMono"]))

    doc.build(story)
    return path


def generate_system_report(db: Session, title: str) -> Path:
    settings = get_settings()
    reports_dir = settings.data_dir / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path = reports_dir / f"platform_summary_{timestamp}.pdf"
    styles = _styles()
    counts = {
        "events": int(db.scalar(select(func.count()).select_from(Event)) or 0),
        "real_events": int(db.scalar(select(func.count()).select_from(Event).where(Event.is_synthetic.is_(False))) or 0),
        "synthetic_events": int(db.scalar(select(func.count()).select_from(Event).where(Event.is_synthetic.is_(True))) or 0),
        "observations": int(db.scalar(select(func.count()).select_from(Observation)) or 0),
        "real_observations": int(db.scalar(select(func.count()).select_from(Observation).where(Observation.is_synthetic.is_(False))) or 0),
        "synthetic_observations": int(db.scalar(select(func.count()).select_from(Observation).where(Observation.is_synthetic.is_(True))) or 0),
        "stations": int(db.scalar(select(func.count()).select_from(Station)) or 0),
        "sensors": int(db.scalar(select(func.count()).select_from(Sensor)) or 0),
        "experiments": int(db.scalar(select(func.count()).select_from(Experiment)) or 0),
        "benchmarks": int(db.scalar(select(func.count()).select_from(BenchmarkRun)) or 0),
        "datasets": int(db.scalar(select(func.count()).select_from(Dataset)) or 0),
        "competitors": int(db.scalar(select(func.count()).select_from(Competitor)) or 0),
        "classifications": int(db.scalar(select(func.count()).select_from(ClassificationResult)) or 0),
    }
    doc = SimpleDocTemplate(
        str(path), pagesize=A4,
        leftMargin=18 * mm, rightMargin=18 * mm, topMargin=18 * mm, bottomMargin=18 * mm,
        title=title, author="SKYQUAKE X",
    )
    story = [
        Paragraph("SKYQUAKE X — Platform Provenance Summary", styles["Title"]),
        Paragraph(html.escape(title), styles["Heading2"]),
        Paragraph(f"Generated {datetime.now(timezone.utc).isoformat()}", styles["BodyText"]),
        Paragraph(
            "This report describes the local platform state and data provenance. It does not claim operational validation.",
            styles["Caveat"],
        ),
        Paragraph("1. Record counts", styles["Heading2"]),
    ]
    rows = [["Measure", "Count"]] + [[key.replace("_", " ").title(), str(value)] for key, value in counts.items()]
    table = _table(rows, styles, widths=[100 * mm, 30 * mm])
    if table:
        story.append(table)
    story.append(Paragraph("2. Verified real sources", styles["Heading2"]))
    sources = [
        "NASA/JPL CNEOS fireball API: real public catalog metadata retrieved on request.",
        "USGS ANSS ComCat API: real public earthquake catalog metadata retrieved on request.",
        "EarthScope and GEOFON FDSN station text services: real public station metadata.",
        "NOAA NWS API: official weather context for US points; not a geophysical observation.",
        "NOAA GOES GLM public object inventory: product metadata only; NetCDF not ingested.",
        "Zenodo 15868512: curated 71-event Southwestern Ontario meteor summary tables (CC BY 4.0).",
    ]
    for item in sources:
        story.append(Paragraph(f"• {html.escape(item)}", styles["BodyText"]))
    story.append(Paragraph("3. Explicit exclusions", styles["Heading2"]))
    exclusions = [
        "No raw optical or infrasound archives from the Zenodo dataset are bundled.",
        "No synthetic waveform is substituted for a real summary-table event.",
        "No benchmark metric is a real-world performance claim.",
        "No synthetic event is presented as observed data.",
        "No known operational early-warning capability is claimed.",
    ]
    for item in exclusions:
        story.append(Paragraph(f"• {html.escape(item)}", styles["BodyText"]))
    story.append(Paragraph("4. Method notes", styles["Heading2"]))
    methods = [
        "Evidence fusion uses explicit modality rules and softmax-normalized hypothesis weights.",
        "Coverage is geometric distance coverage, not probability of detection.",
        "Laboratories record seed, parameters and a config hash for reproducibility.",
        "Benchmark models are fit with scikit-learn on generated event-level synthetic data.",
    ]
    for item in methods:
        story.append(Paragraph(f"• {html.escape(item)}", styles["BodyText"]))
    story.append(Paragraph("Generated by SKYQUAKE X — local scientific research platform.", styles["SmallMono"]))
    doc.build(story)
    return path


def _fmt(value: object, digits: int = 3) -> str:
    if value is None:
        return "not available"
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, float):
        if value != 0 and (abs(value) >= 1.0e5 or abs(value) < 1.0e-3):
            return f"{value:.3e}"
        return f"{value:.{digits}f}"
    return str(value)


def generate_simulation_report(db: Session, run: SimulationRun, title: str) -> Path:
    """Build a PDF report for one SYNTHETIC_SIMULATION run.

    The report deliberately keeps ground truth and the independent estimate in
    separate sections so that the estimator is not credited with information it
    never received.
    """
    settings = get_settings()
    reports_dir = settings.data_dir / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path = reports_dir / f"{_safe_filename(run.run_code)}_{timestamp}.pdf"
    styles = _styles()
    result = run.result or {}
    truth = result.get("ground_truth") or {}
    localization = result.get("localization") or {}
    classification = result.get("classification") or {}
    infrasound = result.get("infrasound") or {}
    seismic = result.get("seismic") or {}
    network = result.get("network") or {}
    scenario = result.get("scenario") or {}

    doc = SimpleDocTemplate(
        str(path),
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
        title=title,
        author="SKYQUAKE X",
    )
    story = [
        Paragraph("SKYQUAKE X - Meteor Impact and Multi-Physics Simulation Report", styles["Title"]),
        Paragraph(html.escape(title), styles["Heading2"]),
        Paragraph(f"Run code: {html.escape(run.run_code)}", styles["BodyText"]),
        Paragraph(f"Generated: {datetime.now(timezone.utc).isoformat()}", styles["BodyText"]),
        Paragraph(
            "PROVENANCE: SYNTHETIC_SIMULATION. This document describes a reduced-order numerical scenario. "
            "It is not observed data, not a forecast, and not an operational warning product.",
            styles["Caveat"],
        ),
        Paragraph("1. Scenario", styles["Heading2"]),
    ]
    scenario_rows = [
        ["Field", "Value"],
        ["Name", run.name],
        ["Scenario type", run.scenario_type],
        ["Seed", str(run.seed)],
        ["Engine version", run.engine_version],
        ["Config hash", run.config_hash],
        ["Runtime (ms)", _fmt(run.runtime_ms, 1)],
        ["Parameter count", str(scenario.get("parameter_count", 24))],
    ]
    table = _table(scenario_rows, styles, widths=[55 * mm, 115 * mm])
    if table:
        story.append(table)

    story.append(Paragraph("2. Scenario parameters", styles["Heading2"]))
    param_rows = [["Parameter", "Value"]] + [
        [str(key), _fmt(value)] for key, value in sorted((run.parameters or {}).items()) if not str(key).startswith("_")
    ]
    table = _table(param_rows, styles, widths=[85 * mm, 85 * mm])
    if table:
        story.append(table)

    story.append(Paragraph("3. Ground truth (simulation output)", styles["Heading2"]))
    truth_rows = [
        ["Quantity", "Value"],
        ["Event type", _fmt(truth.get("event_type"))],
        ["Latitude (deg)", _fmt(truth.get("latitude"), 5)],
        ["Longitude (deg)", _fmt(truth.get("longitude"), 5)],
        ["Altitude (km)", _fmt(truth.get("altitude_km"))],
        ["UTC", _fmt(truth.get("utc"))],
        ["Deposited energy (J)", _fmt(truth.get("total_deposited_energy_j"))],
        ["Peak deposition power (W)", _fmt(truth.get("peak_deposition_power_w"))],
        ["Fragmentation", _fmt(truth.get("fragmentation_state"))],
    ]
    table = _table(truth_rows, styles, widths=[65 * mm, 105 * mm])
    if table:
        story.append(table)
    story.append(
        Paragraph(
            "Ground truth is produced by the simulation engine. The localization section never receives it.",
            styles["SmallMono"],
        )
    )

    story.append(Paragraph("4. Virtual sensor network", styles["Heading2"]))
    story.append(
        Paragraph(
            html.escape(
                f"Preset: {network.get('preset')}; stations: {network.get('station_count')}; "
                f"infrasound channels: {network.get('infrasound_station_count')}; "
                f"seismic channels: {network.get('seismic_station_count')}."
            ),
            styles["BodyText"],
        )
    )
    station_rows = [["Station", "Kind", "Latitude", "Longitude"]]
    for station in (network.get("stations") or [])[:16]:
        station_rows.append(
            [
                station.get("station_code", ""),
                station.get("station_kind", ""),
                _fmt(station.get("latitude"), 4),
                _fmt(station.get("longitude"), 4),
            ]
        )
    table = _table(station_rows, styles, widths=[35 * mm, 40 * mm, 45 * mm, 45 * mm])
    if table:
        story.append(table)

    story.append(Paragraph("5. Observation summaries", styles["Heading2"]))
    infra_summary = infrasound.get("summary") or {}
    seis_summary = seismic.get("summary") or {}
    obs_rows = [
        ["Channel", "Stations", "Detected", "Max SNR (dB)"],
        ["Infrasound", str(infra_summary.get("station_count", 0)), str(infra_summary.get("detected_count", 0)), _fmt(infra_summary.get("median_snr_db"), 2)],
        ["Seismic", str(seis_summary.get("station_count", 0)), str(seis_summary.get("detected_count", 0)), _fmt(seis_summary.get("max_snr_db"), 2)],
    ]
    table = _table(obs_rows, styles, widths=[45 * mm, 35 * mm, 35 * mm, 55 * mm])
    if table:
        story.append(table)

    story.append(Paragraph("6. Independent localization", styles["Heading2"]))
    if localization.get("status") == "estimated":
        estimate = localization.get("estimate") or {}
        errors = localization.get("errors") or {}
        uncertainty = localization.get("uncertainty") or {}
        loc_rows = [
            ["Quantity", "Value"],
            ["Modality", _fmt(localization.get("modality"))],
            ["Latitude estimate (deg)", _fmt(estimate.get("latitude"), 5)],
            ["Longitude estimate (deg)", _fmt(estimate.get("longitude"), 5)],
            ["Origin time UTC", _fmt(estimate.get("utc"))],
            ["Effective celerity (m/s)", _fmt(estimate.get("celerity_m_s"), 2)],
            ["Horizontal error (km)", _fmt(errors.get("horizontal_error_km"), 2)],
            ["Origin-time error (s)", _fmt(errors.get("time_error_s"), 2)],
            ["95% horizontal uncertainty (km)", _fmt(uncertainty.get("horizontal_95pct_km"), 2)],
            ["Confidence (heuristic)", _fmt(localization.get("confidence"), 3)],
        ]
    else:
        loc_rows = [
            ["Quantity", "Value"],
            ["Status", _fmt(localization.get("status"))],
            ["Reason", _fmt(localization.get("reason"))],
        ]
    table = _table(loc_rows, styles, widths=[75 * mm, 95 * mm])
    if table:
        story.append(table)

    story.append(Paragraph("7. Evidence-based classification", styles["Heading2"]))
    cls_rows = [
        ["Field", "Value"],
        ["Label", _fmt(classification.get("label"))],
        ["Classification confidence", _fmt(classification.get("classification_confidence"), 3)],
        ["Detection confidence", _fmt(classification.get("detection_confidence"), 3)],
        ["Data quality", _fmt(classification.get("data_quality"), 3)],
        ["Detection count", _fmt(classification.get("detection_count"))],
    ]
    for item in (classification.get("evidence") or [])[:6]:
        cls_rows.append([item.get("observation", ""), f"{item.get('value')} ({item.get('direction')})"])
    table = _table(cls_rows, styles, widths=[65 * mm, 105 * mm])
    if table:
        story.append(table)
    story.append(
        Paragraph(
            "Detection confidence, classification confidence, data quality and localization uncertainty "
            "are separate quantities and are not interchangeable.",
            styles["SmallMono"],
        )
    )

    story.append(Paragraph("8. Assumptions and limitations", styles["Heading2"]))
    for item in (result.get("assumptions") or [])[:12]:
        story.append(Paragraph(f"- {html.escape(str(item))}", styles["BodyText"]))
    for item in (result.get("limitations") or [])[:12]:
        story.append(Paragraph(f"- {html.escape(str(item))}", styles["BodyText"]))

    story.append(Paragraph("9. External resource policy", styles["Heading2"]))
    story.append(
        Paragraph(
            "Only the 13 approved external resources are referenced by the simulation center. "
            "No matching observational dataset was ingested where public access required credentials. "
            "No generated waveform is presented as a real measurement.",
            styles["BodyText"],
        )
    )
    story.append(Paragraph("Generated by SKYQUAKE X - SYNTHETIC_SIMULATION.", styles["SmallMono"]))
    doc.build(story)
    return path
