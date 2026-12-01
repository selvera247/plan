"""HTTP routes for the DM–FDE Delivery Operating System."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query

from application.delivery.service import DeliveryService
from domain.delivery.artifacts import ARTIFACT_TYPES
from interfaces.api.delivery_schemas import (
    AdvanceEngagementRequest,
    CreateEngagementRequest,
    DecideArtifactRequest,
    DraftArtifactRequest,
    EditArtifactRequest,
    ExtractPatternRequest,
    SubmitArtifactRequest,
    UpdateEngagementRequest,
)
from interfaces.api.deps import get_delivery_service, require_api_key

router = APIRouter(prefix="/v1/delivery", tags=["delivery"])


@router.post("/engagements")
def create_engagement(
    body: CreateEngagementRequest,
    _: str | None = Depends(require_api_key),
    svc: DeliveryService = Depends(get_delivery_service),
) -> dict:
    return svc.create_engagement(
        title=body.title,
        client_name=body.client_name,
        dm_name=body.dm_name,
        fde_lead_name=body.fde_lead_name,
        summary=body.summary,
        context=body.context,
        auto_start_discovery=body.auto_start_discovery,
    )


@router.get("/engagements")
def list_engagements(
    limit: int = Query(50, ge=1, le=200),
    status: str | None = None,
    _: str | None = Depends(require_api_key),
    svc: DeliveryService = Depends(get_delivery_service),
) -> dict:
    items = svc.list_engagements(limit=limit, status=status)
    return {"engagements": items, "count": len(items)}


@router.get("/engagements/{engagement_id}")
def get_engagement(
    engagement_id: str,
    _: str | None = Depends(require_api_key),
    svc: DeliveryService = Depends(get_delivery_service),
) -> dict:
    try:
        return svc.get_engagement(engagement_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.patch("/engagements/{engagement_id}")
def update_engagement(
    engagement_id: str,
    body: UpdateEngagementRequest,
    _: str | None = Depends(require_api_key),
    svc: DeliveryService = Depends(get_delivery_service),
) -> dict:
    try:
        return svc.update_engagement(
            engagement_id,
            summary=body.summary,
            context=body.context,
            actor_name=body.actor_name,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/engagements/{engagement_id}/advance")
def advance_engagement(
    engagement_id: str,
    body: AdvanceEngagementRequest,
    _: str | None = Depends(require_api_key),
    svc: DeliveryService = Depends(get_delivery_service),
) -> dict:
    try:
        return svc.advance_engagement(
            engagement_id,
            actor_role=body.actor_role,
            actor_name=body.actor_name,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/engagements/{engagement_id}/artifacts/{artifact_type}/draft")
def draft_artifact(
    engagement_id: str,
    artifact_type: str,
    body: DraftArtifactRequest,
    _: str | None = Depends(require_api_key),
    svc: DeliveryService = Depends(get_delivery_service),
) -> dict:
    if artifact_type not in ARTIFACT_TYPES:
        raise HTTPException(status_code=400, detail=f"unknown artifact type: {artifact_type}")
    try:
        return svc.draft_artifact(
            engagement_id,
            artifact_type,  # type: ignore[arg-type]
            extra_notes=body.extra_notes,
            actor_name=body.actor_name,
            prefer_llm=body.prefer_llm,
            force_redraft=body.force_redraft,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("/engagements/{engagement_id}/artifacts")
def list_artifacts(
    engagement_id: str,
    _: str | None = Depends(require_api_key),
    svc: DeliveryService = Depends(get_delivery_service),
) -> dict:
    try:
        bundle = svc.get_engagement(engagement_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"artifacts": bundle["artifacts"], "count": len(bundle["artifacts"])}


@router.get("/artifacts/{artifact_id}")
def get_artifact(
    artifact_id: str,
    _: str | None = Depends(require_api_key),
    svc: DeliveryService = Depends(get_delivery_service),
) -> dict:
    try:
        return svc.get_artifact(artifact_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/artifacts/{artifact_id}/versions")
def list_versions(
    artifact_id: str,
    _: str | None = Depends(require_api_key),
    svc: DeliveryService = Depends(get_delivery_service),
) -> dict:
    try:
        versions = svc.list_artifact_versions(artifact_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"versions": versions, "count": len(versions)}


@router.patch("/artifacts/{artifact_id}")
def edit_artifact(
    artifact_id: str,
    body: EditArtifactRequest,
    _: str | None = Depends(require_api_key),
    svc: DeliveryService = Depends(get_delivery_service),
) -> dict:
    try:
        return svc.edit_artifact(
            artifact_id,
            body=body.body,
            actor_role=body.actor_role,
            actor_name=body.actor_name,
            change_summary=body.change_summary,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/artifacts/{artifact_id}/submit")
def submit_artifact(
    artifact_id: str,
    body: SubmitArtifactRequest,
    _: str | None = Depends(require_api_key),
    svc: DeliveryService = Depends(get_delivery_service),
) -> dict:
    try:
        return svc.submit_for_review(
            artifact_id,
            actor_role=body.actor_role,
            actor_name=body.actor_name,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/artifacts/{artifact_id}/decide")
def decide_artifact(
    artifact_id: str,
    body: DecideArtifactRequest,
    _: str | None = Depends(require_api_key),
    svc: DeliveryService = Depends(get_delivery_service),
) -> dict:
    try:
        return svc.decide_artifact(
            artifact_id,
            role=body.role,
            actor_name=body.actor_name,
            decision=body.decision,
            comment=body.comment,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("/engagements/{engagement_id}/audit")
def engagement_audit(
    engagement_id: str,
    limit: int = Query(100, ge=1, le=500),
    _: str | None = Depends(require_api_key),
    svc: DeliveryService = Depends(get_delivery_service),
) -> dict:
    try:
        events = svc.list_audit(engagement_id, limit=limit)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"events": events, "count": len(events)}


@router.post("/engagements/{engagement_id}/extract-pattern")
def extract_pattern(
    engagement_id: str,
    body: ExtractPatternRequest,
    _: str | None = Depends(require_api_key),
    svc: DeliveryService = Depends(get_delivery_service),
) -> dict:
    try:
        return svc.extract_pattern(
            engagement_id,
            actor_role=body.actor_role,
            actor_name=body.actor_name,
            name=body.name,
            tags=body.tags,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("/patterns")
def list_patterns(
    limit: int = Query(50, ge=1, le=200),
    q: str | None = None,
    _: str | None = Depends(require_api_key),
    svc: DeliveryService = Depends(get_delivery_service),
) -> dict:
    items = svc.list_patterns(limit=limit, query=q)
    return {"patterns": items, "count": len(items)}


@router.get("/patterns/{kit_id}")
def get_pattern(
    kit_id: str,
    _: str | None = Depends(require_api_key),
    svc: DeliveryService = Depends(get_delivery_service),
) -> dict:
    try:
        return svc.get_pattern(kit_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
