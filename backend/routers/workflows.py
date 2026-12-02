from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import User, Workflow, WorkflowRun
from ..schemas import WorkflowExecuteRequest
from ..security import audit, current_user, enforce_write_rate, write_access
from ..serializers import row_dict
from ..workflow_engine import NODE_TYPES, execute_graph, validate_graph

router = APIRouter(tags=["workflows"])

NODE_METADATA = {
    "filter": {"label": "Band-pass filter", "description": "Zero-phase Butterworth filter on a stored waveform.", "requires_observation": True, "defaults": {"low_cut_hz": 0.2, "high_cut_hz": 8.0}},
    "features": {"label": "Extract features", "description": "Compute spectral, transient and quality features.", "requires_observation": True, "defaults": {}},
    "fusion": {"label": "Evidence fusion", "description": "Fuse all modalities linked to the input observation's event.", "requires_observation": True, "defaults": {"include_ablation": True}},
    "classify": {"label": "Classify event", "description": "Alias of evidence fusion for explicit graph naming.", "requires_observation": True, "defaults": {}},
    "review_gate": {"label": "Human review gate", "description": "Route to review when uncertainty or incompleteness is high.", "requires_observation": False, "defaults": {"uncertainty_threshold": 0.64}},
    "station_inventory": {"label": "Station inventory", "description": "Count real and synthetic stations and active status.", "requires_observation": False, "defaults": {}},
    "coverage": {"label": "Geometric coverage", "description": "Compute circular sensing-radius coverage on a global grid.", "requires_observation": False, "defaults": {"grid_step_deg": 10.0, "sensing_radius_km": 2500.0, "include_virtual": True}},
    "summary": {"label": "Summary", "description": "Summarize available workflow state without inventing values.", "requires_observation": False, "defaults": {}},
    "threshold": {"label": "Detection threshold", "description": "Compare processed detection score against a threshold.", "requires_observation": False, "defaults": {"detection_threshold": 0.35}},
    "report_payload": {"label": "Report payload", "description": "Assemble a report-ready payload from available stages.", "requires_observation": False, "defaults": {}},
}


def _workflow_dict(row: Workflow) -> dict[str, Any]:
    data = row_dict(row)
    graph = row.graph or {}
    data["node_count"] = len(graph.get("nodes") or [])
    data["edge_count"] = len(graph.get("edges") or [])
    return data


@router.get("/workflows")
def list_workflows(db: Session = Depends(get_db)) -> dict:
    rows = db.scalars(select(Workflow).order_by(Workflow.updated_at.desc(), Workflow.id.desc())).all()
    return {"items": [_workflow_dict(row) for row in rows], "total": len(rows)}


@router.get("/workflows/node-types")
def node_types() -> dict:
    return {
        "items": [
            {"type": key, **value}
            for key, value in NODE_METADATA.items()
        ],
        "notice": "All workflow nodes run real computations on stored data; missing inputs produce explicit failed nodes.",
    }


@router.post("/workflows/validate")
def validate_workflow(payload: dict[str, Any]) -> dict:
    graph = payload.get("graph", payload)
    try:
        ordered, edges = validate_graph(graph)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {
        "valid": True,
        "ordered_nodes": [{"id": node["id"], "type": node["type"], "label": node.get("label", node["id"])} for node in ordered],
        "edge_count": len(edges),
    }


@router.post("/workflows", status_code=201)
def create_workflow(
    payload: dict[str, Any],
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(write_access),
) -> dict:
    enforce_write_rate(request)
    name = str(payload.get("name", "")).strip()
    if len(name) < 3:
        raise HTTPException(status_code=422, detail="Workflow name must contain at least 3 characters")
    graph = payload.get("graph") or {}
    try:
        validate_graph(graph)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    workflow = Workflow(
        name=name,
        description=str(payload.get("description", "")),
        graph=graph,
        created_by=user.email,
    )
    db.add(workflow)
    db.flush()
    audit(db, user, "workflow.created", workflow.workflow_code, {"nodes": len(graph.get("nodes") or [])})
    db.commit()
    return {"workflow": _workflow_dict(workflow)}


@router.get("/workflows/{workflow_id}")
def get_workflow(workflow_id: int, db: Session = Depends(get_db)) -> dict:
    row = db.get(Workflow, workflow_id)
    if not row:
        raise HTTPException(status_code=404, detail="Workflow not found")
    runs = db.scalars(select(WorkflowRun).where(WorkflowRun.workflow_id == row.id).order_by(WorkflowRun.started_at.desc()).limit(10)).all()
    return {"workflow": _workflow_dict(row), "recent_runs": [row_dict(run) for run in runs]}


@router.put("/workflows/{workflow_id}")
def update_workflow(
    workflow_id: int,
    payload: dict[str, Any],
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(write_access),
) -> dict:
    enforce_write_rate(request)
    row = db.get(Workflow, workflow_id)
    if not row:
        raise HTTPException(status_code=404, detail="Workflow not found")
    if "graph" in payload:
        try:
            validate_graph(payload["graph"])
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        row.graph = payload["graph"]
    if "name" in payload:
        name = str(payload["name"]).strip()
        if len(name) < 3:
            raise HTTPException(status_code=422, detail="Workflow name must contain at least 3 characters")
        row.name = name
    if "description" in payload:
        row.description = str(payload["description"])
    row.version += 1
    row.updated_at = datetime.now(timezone.utc)
    audit(db, user, "workflow.updated", row.workflow_code, {"version": row.version})
    db.commit()
    return {"workflow": _workflow_dict(row)}


@router.delete("/workflows/{workflow_id}")
def delete_workflow(
    workflow_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(write_access),
) -> dict:
    row = db.get(Workflow, workflow_id)
    if not row:
        raise HTTPException(status_code=404, detail="Workflow not found")
    code = row.workflow_code
    if user.role not in {"administrator", "researcher"}:
        raise HTTPException(status_code=403, detail="Only researchers or administrators may delete workflows")
    db.delete(row)
    audit(db, user, "workflow.deleted", code, {})
    db.commit()
    return {"deleted": True, "workflow_code": code}


@router.post("/workflows/run")
def run_workflow(
    payload: WorkflowExecuteRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> dict:
    enforce_write_rate(request)
    graph = payload.graph
    workflow_id = payload.workflow_id
    if workflow_id and not graph:
        workflow = db.get(Workflow, workflow_id)
        if not workflow:
            raise HTTPException(status_code=404, detail="Workflow not found")
        graph = workflow.graph
    try:
        run = execute_graph(
            db,
            graph,
            input_observation_id=payload.input_observation_id,
            seed=payload.seed,
            workflow_id=workflow_id,
        )
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    audit(db, user, "workflow.run", str(workflow_id or "ephemeral"), {"status": run.status, "run_id": run.id})
    db.commit()
    return {
        "run": row_dict(run),
        "notice": "Node results are computed from stored data. Failed or skipped nodes are reported explicitly.",
    }


@router.post("/workflows/{workflow_id}/run")
def run_saved_workflow(
    workflow_id: int,
    request: Request,
    payload: dict[str, Any] | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> dict:
    enforce_write_rate(request)
    workflow = db.get(Workflow, workflow_id)
    if not workflow:
        raise HTTPException(status_code=404, detail="Workflow not found")
    body = payload or {}
    try:
        run = execute_graph(
            db,
            workflow.graph,
            input_observation_id=body.get("input_observation_id"),
            seed=int(body.get("seed", 42)),
            workflow_id=workflow.id,
        )
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    audit(db, user, "workflow.run", workflow.workflow_code, {"status": run.status, "run_id": run.id})
    db.commit()
    return {"run": row_dict(run), "workflow": _workflow_dict(workflow)}


@router.get("/workflow-runs")
def list_runs(
    workflow_id: int | None = None,
    status: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> dict:
    query = select(WorkflowRun)
    count_query = select(func.count()).select_from(WorkflowRun)
    if workflow_id:
        query = query.where(WorkflowRun.workflow_id == workflow_id)
        count_query = count_query.where(WorkflowRun.workflow_id == workflow_id)
    if status:
        query = query.where(WorkflowRun.status == status)
        count_query = count_query.where(WorkflowRun.status == status)
    total = int(db.scalar(count_query) or 0)
    rows = db.scalars(query.order_by(WorkflowRun.started_at.desc(), WorkflowRun.id.desc()).limit(limit)).all()
    return {"items": [row_dict(row) for row in rows], "total": total}


@router.get("/workflow-runs/{run_id}")
def get_run(run_id: int, db: Session = Depends(get_db)) -> dict:
    row = db.get(WorkflowRun, run_id)
    if not row:
        raise HTTPException(status_code=404, detail="Workflow run not found")
    return {"run": row_dict(row)}
