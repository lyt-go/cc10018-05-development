"""赤潮解除核验路由：观测录入/更正、解除核验提交与受理、航次确认页。

路由层只做参数转发，全部业务判断在 services/relief.py。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.relief import relief_workflow

router = APIRouter(prefix="/api/red-tide-relief", tags=["赤潮解除核验"])


class ObservationPayload(BaseModel):
    观测日期: str
    藻密度: str
    观测海域: str | None = None
    观测人: str | None = None


class CorrectionPayload(BaseModel):
    新藻密度: str
    更正说明: str | None = None


class ReliefRequestPayload(BaseModel):
    计划复采日期: str | None = None
    提交人: str | None = None
    备注: str | None = None


class ReviewPayload(BaseModel):
    结论: str = Field(description="受理 或 不予受理")
    核验人: str | None = None
    意见: str | None = None


def _result(ok: bool, message: str, entry: dict[str, Any] | None = None, **extra: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {"ok": ok, "message": message, "entry": entry}
    payload.update(extra)
    return payload


@router.get("/cases/{rt_id}")
def get_case(rt_id: int) -> dict[str, Any]:
    case = relief_workflow.case_view(rt_id)
    if case is None:
        raise HTTPException(status_code=404, detail=f"赤潮记录 {rt_id} 不存在或已归档")
    return case


@router.post("/cases/{rt_id}/observations")
def add_observation(rt_id: int, payload: ObservationPayload) -> dict[str, Any]:
    entry, message, record = relief_workflow.add_observation(
        rt_id,
        observe_date=payload.观测日期,
        density_text=payload.藻密度,
        sea_area=payload.观测海域,
        observer=payload.观测人,
    )
    if entry is None:
        raise HTTPException(status_code=400, detail=message)
    return _result(True, message, entry, observation=record)


@router.post("/cases/{rt_id}/observations/{obs_id}/correction")
def correct_observation(rt_id: int, obs_id: int, payload: CorrectionPayload) -> dict[str, Any]:
    entry, message = relief_workflow.correct_observation(
        rt_id, obs_id, new_density_text=payload.新藻密度, note=payload.更正说明)
    if entry is None:
        raise HTTPException(status_code=400, detail=message)
    return _result(True, message, entry)


@router.post("/cases/{rt_id}/requests")
def submit_relief_request(rt_id: int, payload: ReliefRequestPayload) -> dict[str, Any]:
    entry, message = relief_workflow.submit_request(
        rt_id,
        plan_date=payload.计划复采日期,
        submitter=payload.提交人,
        remark=payload.备注,
    )
    if entry is None:
        raise HTTPException(status_code=404, detail=message)
    return _result(True, message, entry)


@router.post("/requests/{request_id}/review")
def review_request(request_id: str, payload: ReviewPayload) -> dict[str, Any]:
    entry, message = relief_workflow.review_request(
        request_id,
        decision=payload.结论,
        reviewer=payload.核验人,
        opinion=payload.意见,
    )
    if entry is None:
        raise HTTPException(status_code=400, detail=message)
    return _result(True, message, entry)


@router.get("/voyages/{voyage_id}/confirmation")
def voyage_confirmation(voyage_id: int) -> dict[str, Any]:
    view = relief_workflow.voyage_confirmation(voyage_id)
    if view is None:
        raise HTTPException(status_code=404, detail=f"航次档案 {voyage_id} 不存在或已归档")
    return view
