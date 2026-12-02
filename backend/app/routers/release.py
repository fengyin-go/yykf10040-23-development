"""钢筋浇筑放行办理专用接口。

路由层只做协议适配，所有核验与跨模块状态流转都在 ReleaseService 内完成。
业务失败统一返回 200 + ActionResult(ok=False, message=...)，与通用资源接口一致，
前端可直接把 message 展示给现场人员。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body

from app.schemas import ActionResult
from app.services import service_for

router = APIRouter(prefix="/api/release", tags=["钢筋浇筑放行"])


def _service():
    service = service_for("release")
    assert service is not None
    return service


def _unwrap(payload: dict[str, Any]) -> dict[str, Any]:
    """同时兼容扁平载荷与 {values: {...}} 两种提交形态。"""
    values = payload.get("values")
    if isinstance(values, dict):
        return values
    return payload


@router.post("", response_model=ActionResult)
def create_receipt(payload: dict[str, Any] = Body(...)) -> ActionResult:
    """POST /api/release：与通用资源集合同路径，但按放行签发规则核验并返回完整消息。"""
    entry, message = _service().issue_receipt(_unwrap(payload))
    return ActionResult(ok=entry is not None, message=message, entry=entry)


@router.get("/board")
def release_board() -> dict[str, Any]:
    """办理看板：新放行办理、历史补件、回执台账与钢筋同步待办。"""
    return _service().board()


@router.post("/issue", response_model=ActionResult)
def issue_receipt(payload: dict[str, Any] = Body(...)) -> ActionResult:
    entry, message = _service().issue_receipt(_unwrap(payload))
    return ActionResult(ok=entry is not None, message=message, entry=entry)


@router.post("/start", response_model=ActionResult)
def start_pour(payload: dict[str, Any] = Body(...)) -> ActionResult:
    entry, message = _service().start_pour(_unwrap(payload))
    return ActionResult(ok=entry is not None, message=message, entry=entry)


@router.post("/backfill", response_model=ActionResult)
def backfill_first_pour(payload: dict[str, Any] = Body(...)) -> ActionResult:
    entry, message = _service().backfill_first_pour(_unwrap(payload))
    return ActionResult(ok=entry is not None, message=message, entry=entry)
