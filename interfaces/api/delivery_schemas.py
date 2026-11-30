"""Pydantic models for the DM–FDE Delivery OS API."""

from __future__ import annotations

from typing import Any, Literal, Optional

from pydantic import BaseModel, Field


class CreateEngagementRequest(BaseModel):
    title: str
    client_name: str
    dm_name: str
    fde_lead_name: str
    summary: str = ""
    context: dict[str, Any] = Field(default_factory=dict)
    auto_start_discovery: bool = True


class UpdateEngagementRequest(BaseModel):
    summary: Optional[str] = None
    context: Optional[dict[str, Any]] = None
    actor_name: str = "operator"


class AdvanceEngagementRequest(BaseModel):
    actor_role: Literal["dm", "fde_lead"] = "dm"
    actor_name: str = "operator"


class DraftArtifactRequest(BaseModel):
    extra_notes: str = ""
    actor_name: str = "system"
    prefer_llm: bool = True
    force_redraft: bool = False


class EditArtifactRequest(BaseModel):
    body: dict[str, Any]
    actor_role: Literal["dm", "fde_lead", "operator"] = "operator"
    actor_name: str
    change_summary: str = "human edit"


class SubmitArtifactRequest(BaseModel):
    actor_role: Literal["dm", "fde_lead", "operator"] = "operator"
    actor_name: str


class DecideArtifactRequest(BaseModel):
    role: Literal["dm", "fde_lead"]
    actor_name: str
    decision: Literal["approve", "reject"]
    comment: str = ""


class ExtractPatternRequest(BaseModel):
    name: Optional[str] = None
    tags: Optional[list[str]] = None
    actor_role: Literal["dm", "fde_lead"] = "fde_lead"
    actor_name: str = "operator"


class ActorRequest(BaseModel):
    actor_role: Literal["dm", "fde_lead", "operator"] = "operator"
    actor_name: str = "operator"
