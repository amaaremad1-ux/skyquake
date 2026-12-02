from __future__ import annotations

from collections import Counter

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Competitor
from ..serializers import row_dict

router = APIRouter(prefix="/competitors", tags=["competitive research"])


@router.get("")
def list_competitors(
    q: str | None = None,
    category: str | None = None,
    relationship: str | None = None,
    db: Session = Depends(get_db),
) -> dict:
    query = select(Competitor)
    if q:
        pattern = f"%{q}%"
        query = query.where(or_(
            Competitor.name.ilike(pattern),
            Competitor.acronym.ilike(pattern),
            Competitor.scientific_purpose.ilike(pattern),
        ))
    if category:
        query = query.where(Competitor.category == category)
    if relationship:
        query = query.where(Competitor.relationships == relationship)
    rows = db.scalars(query.order_by(Competitor.category, Competitor.name)).all()
    categories = [row[0] for row in db.execute(select(Competitor.category).distinct()).all()]
    return {
        "items": [row_dict(row) for row in rows],
        "total": len(rows),
        "categories": sorted(categories),
        "notice": "Curated from public official-source material. Comparison status reflects documented public information, not private capability assessments.",
    }


@router.get("/landscape")
def landscape(db: Session = Depends(get_db)) -> dict:
    rows = db.scalars(select(Competitor)).all()
    categories = Counter(row.category for row in rows)
    relationships = Counter(row.relationships for row in rows)
    modality_counts: Counter[str] = Counter()
    for row in rows:
        for modality in row.modalities or []:
            modality_counts[modality] += 1
    capability_counts: Counter[str] = Counter()
    for row in rows:
        for capability in row.capabilities or []:
            capability_counts[capability] += 1
    sources = set()
    for row in rows:
        for ref in row.references or []:
            if isinstance(ref, dict):
                sources.add((ref.get("title") or ref.get("url") or "", ref.get("url") or ""))
            else:
                sources.add((str(ref), ""))
    return {
        "total_systems": len(rows),
        "direct_systems": relationships.get("direct", 0),
        "adjacent_systems": relationships.get("adjacent", 0),
        "public_api_systems": sum(1 for row in rows if row.public_api),
        "category_counts": dict(categories.most_common()),
        "relationship_counts": dict(relationships),
        "modality_coverage": dict(modality_counts.most_common()),
        "capability_coverage": dict(capability_counts.most_common()),
        "reference_sources": [{"title": title, "url": url} for title, url in sorted(sources) if title or url],
        "derivation": "Counts are derived directly from the curated competitor catalog fields stored in the local database.",
    }


@router.get("/matrix")
def comparison_matrix(
    category: str | None = None,
    relationship: str | None = None,
    db: Session = Depends(get_db),
) -> dict:
    query = select(Competitor)
    if category:
        query = query.where(Competitor.category == category)
    if relationship:
        query = query.where(Competitor.relationships == relationship)
    rows = db.scalars(query.order_by(Competitor.category, Competitor.name)).all()
    matrix = []
    for row in rows:
        matrix.append({
            "slug": row.slug,
            "name": row.name,
            "acronym": row.acronym,
            "category": row.category,
            "relationship": row.relationships,
            "scope": row.country_or_scope,
            "modalities": row.modalities or [],
            "observation_methods": row.observation_methods or [],
            "public_api": row.public_api,
            "data_availability": row.data_availability,
            "coverage": row.coverage,
            "strength_count": len(row.strengths or []),
            "limitation_count": len(row.documented_limitations or []),
            "opportunity_count": len(row.integration_opportunities or []),
            "research_status": row.research_status,
            "last_verified": row.last_verified,
        })
    return {
        "items": matrix,
        "total": len(matrix),
        "columns": [
            "category", "relationship", "modalities", "public_api", "data_availability",
            "coverage", "strengths", "limitations", "opportunities", "last_verified",
        ],
        "note": "This is a documented-capability matrix, not a scored product ranking or benchmark.",
    }


@router.get("/opportunities")
def opportunities(db: Session = Depends(get_db)) -> dict:
    rows = db.scalars(select(Competitor)).all()
    seen: dict[str, dict] = {}
    for row in rows:
        for item in row.integration_opportunities or []:
            text = str(item).strip()
            if not text:
                continue
            entry = seen.setdefault(text, {"opportunity": text, "systems": [], "categories": set()})
            entry["systems"].append(row.acronym or row.name)
            entry["categories"].add(row.category)
    items = [
        {
            "opportunity": entry["opportunity"],
            "systems": entry["systems"][:12],
            "system_count": len(entry["systems"]),
            "categories": sorted(entry["categories"]),
        }
        for entry in seen.values()
    ]
    items.sort(key=lambda item: (-item["system_count"], item["opportunity"]))
    return {
        "items": items[:60],
        "total": len(items),
        "note": "Opportunities are curated from the stored catalog. They are design hypotheses, not validated market claims.",
    }


@router.get("/{slug}")
def competitor_detail(slug: str, db: Session = Depends(get_db)) -> dict:
    row = db.scalar(select(Competitor).where(Competitor.slug == slug))
    if not row:
        raise HTTPException(status_code=404, detail="Competitor not found")
    return {
        "competitor": row_dict(row),
        "note": "Public-source research snapshot; verify official documentation before relying on any capability.",
    }
