"""钢筋浇筑放行办理领域服务。

业务闭环（S11）：

1. 监理只能凭**同一施工段**、状态为「已确认」的钢筋验收记录签发可持久找回的
   钢筋浇筑放行回执（回执编号即原放行号，带有效期）。
2. 浇筑员开工确认时交出回执：在线开工由服务核验施工段、回执状态与钢筋依据。
3. 现场断网时先按有效回执浇下首盘，并在当班浇筑记录上由监理、浇筑员共同签认
   部位、实际入模时点和原放行号；网络恢复后下一班凭这份签认证据补录。
4. 补录必须同时具备：真实入模时点 + 监理/浇筑员双方签认 + 签认部位 + 原放行号，
   且首盘时点落在原回执有效期内。证据成立时，即使原钢筋记录（如 R10）已被退回，
   也要核销**实际用过的那张原回执/R10**，永久保存首盘时点与原编号。
5. 只有旧回执或只填一个过去日期不能证明已开工；无实际入模的浇筑不能用已退回的
   R10 办开工，须等接续记录（R11）确认后重新签发回执。
6. 同一笔首盘补录重复提交只记一次（幂等），且不得再以 R11 等其他钢筋编号为同一
   浇筑重复核销开工。
7. 核销结果同步回钢筋验收待办：已实际开工并补录的原钢筋记录转入「历史补件」，
   未开工的回执留在「新放行办理」。

所有跨模块写入（release / concrete / rebar）在 store.edit_many 的同一事务内完成。
"""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from app.services.base import BaseModuleService
from app.store import store


# 回执自身的业务状态（与通用 status 并行：status 供工作台通用流转，回执状态供办理看板）
RECEIPT_ACTIVE = "有效"
RECEIPT_REDEEMED = "已核销"
RECEIPT_VOID = "已作废"

MODE_START = "开工确认"
MODE_BACKFILL = "首盘补录"

REBAR_CONFIRMED = "已确认"
REBAR_WITHDRAWN = "已撤回"
REBAR_PENDING = "待确认"


def parse_dt(value: Any) -> datetime | None:
    """宽容解析前端 datetime-local 与常见中文日期串；无法解析返回 None。"""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    text = text.replace("T", " ").replace("/", "-")
    # 去掉可能的秒后时区尾巴
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(str(value).strip().replace("Z", "+00:00")).replace(
            tzinfo=None
        )
    except ValueError:
        return None


def fmt_dt(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%d %H:%M")


def segment_of(row: dict[str, Any], *fields: str) -> str:
    """取施工段标识：优先专用「施工段」字段，退回部位字段的原值。

    刻意只做去空白的精确比较——G12 与 G120 互为子串，绝不能按包含关系判定同段。
    """
    for field in fields:
        value = row.get(field)
        if value is not None and str(value).strip():
            return str(value).strip()
    return ""


class ReleaseService(BaseModuleService):
    MODULE = "release"
    ENTITY = "钢筋浇筑放行回执"
    OPERATION_TERM = "签发放行回执"
    ACTION_HOLD = None
    LIST_FIELDS = [
        "回执编号",
        "施工段",
        "钢筋编号",
        "验收部位",
        "签发时间",
        "有效期起",
        "有效期止",
        "监理签发人",
        "浇筑员签收人",
        "回执状态",
        "核销方式",
        "首盘时点",
        "负责人",
        "附注",
    ]
    REQUIRED_FIELDS = ["回执编号", "施工段", "钢筋编号"]
    STATUS_ORDER = ["草稿", "已签发", "已核销", "已作废"]
    ACTION_RULES = {"作废回执": "已作废"}
    NEGATIVE_ACTIONS = ["作废回执"]

    # ------------------------------------------------------------------ 查询
    def _find_receipt(
        self,
        *,
        receipt_id: Any = None,
        receipt_no: Any = None,
    ) -> dict[str, Any] | None:
        rows = store.rows(self.MODULE)
        if receipt_id not in (None, ""):
            try:
                rid = int(receipt_id)
            except (TypeError, ValueError):
                rid = None
            if rid is not None:
                found = next((row for row in rows if int(row.get("id", -1)) == rid), None)
                if found is not None:
                    return found
        if receipt_no not in (None, ""):
            key = str(receipt_no).strip()
            return next(
                (row for row in rows if str(row.get("回执编号") or "").strip() == key),
                None,
            )
        return None

    @staticmethod
    def _find_concrete(concrete_id: Any) -> dict[str, Any] | None:
        if concrete_id in (None, ""):
            return None
        try:
            cid = int(concrete_id)
        except (TypeError, ValueError):
            return None
        return store.find("concrete", cid)

    @staticmethod
    def _find_rebar(*, rebar_id: Any = None, rebar_no: Any = None) -> dict[str, Any] | None:
        if rebar_id not in (None, ""):
            try:
                row = store.find("rebar", int(rebar_id))
                if row is not None:
                    return row
            except (TypeError, ValueError):
                pass
        if rebar_no not in (None, ""):
            key = str(rebar_no).strip()
            return next(
                (row for row in store.rows("rebar")
                 if str(row.get("登记编号") or "").strip() == key),
                None,
            )
        return None

    def board(self) -> dict[str, Any]:
        """办理看板：新放行办理 / 历史补件 / 在线核销 / 钢筋待办，并附阻断原因。"""
        receipts = list(store.rows(self.MODULE))
        concretes = list(store.rows("concrete"))
        rebars = list(store.rows("rebar"))
        rebar_by_id = {row.get("id"): row for row in rebars}
        rebar_by_no = {str(row.get("登记编号") or ""): row for row in rebars}
        concrete_by_id = {row.get("id"): row for row in concretes}

        enriched: list[dict[str, Any]] = []
        for receipt in receipts:
            rebar = rebar_by_id.get(receipt.get("钢筋验收ID"))
            if rebar is None:
                rebar = rebar_by_no.get(str(receipt.get("钢筋编号") or ""))
            blocker = None
            if receipt.get("回执状态") == RECEIPT_ACTIVE and rebar is not None:
                if rebar.get("status") != REBAR_CONFIRMED:
                    blocker = (
                        f"原钢筋验收 {receipt.get('钢筋编号')} 当前为「{rebar.get('status')}」，"
                        "旧回执不能核销开工；无实际入模的浇筑须等接续钢筋记录确认后重新签发回执"
                    )
            linked = concrete_by_id.get(receipt.get("核销浇筑ID"))
            item = dict(receipt)
            item["rebar_status"] = rebar.get("status") if rebar else None
            item["blocker"] = blocker
            item["linked_concrete"] = linked
            enriched.append(item)

        return {
            "receipts": enriched,
            "new_release": [r for r in enriched if r.get("回执状态") == RECEIPT_ACTIVE],
            "history_supplements": [
                r for r in enriched
                if r.get("回执状态") == RECEIPT_REDEEMED and r.get("核销方式") == MODE_BACKFILL
            ],
            "online_redemptions": [
                r for r in enriched
                if r.get("回执状态") == RECEIPT_REDEEMED and r.get("核销方式") == MODE_START
            ],
            "rebar_todos": [row for row in rebars if row.get("首盘实办")],
            "concretes": concretes,
        }

    # ------------------------------------------------------------ 签发回执
    def create_entry(self, values: dict[str, Any]):
        """通用资源入口 POST /api/release 也走签发核验。

        遵循 BaseModuleService.create_entry 的 (entry, missing_fields) 契约：
        业务核验失败时把完整原因放进 missing 列表，路由层会原样拼进 ok=False 消息。
        专用接口 POST /api/release/issue 返回带完整消息的 ActionResult。
        """
        with store.edit_many(self.MODULE, "rebar"):
            receipt, message = self._issue_receipt(values)
        if receipt is None:
            return None, [message]
        return receipt, []

    def issue_receipt(self, values: dict[str, Any]):
        with store.edit_many(self.MODULE, "rebar"):
            return self._issue_receipt(values)

    def _issue_receipt(self, values: dict[str, Any]):
        segment = str(values.get("施工段") or "").strip()
        rebar_no = str(values.get("钢筋编号") or values.get("rebar_no") or "").strip()
        rebar_id = values.get("钢筋验收ID") or values.get("rebar_id")
        if not segment:
            return None, "缺少施工段：放行回执必须标明同一施工段（如 G12、G120）"

        rebar = self._find_rebar(rebar_id=rebar_id, rebar_no=rebar_no or None)
        if rebar is None:
            return None, f"找不到钢筋验收记录：{rebar_no or rebar_id or '未指定'}"
        if rebar.get("status") != REBAR_CONFIRMED:
            return None, (
                f"放行依据未生效：钢筋验收 {rebar.get('登记编号')} 当前状态为"
                f"「{rebar.get('status')}」，只有已签认生效的钢筋记录才能签发放行回执"
            )

        rebar_segment = segment_of(rebar, "施工段", "验收部位")
        if rebar_segment != segment:
            return None, (
                f"施工段不一致，禁止签发：申请施工段为「{segment}」，"
                f"钢筋验收 {rebar.get('登记编号')} 属于「{rebar_segment}」；"
                "放行必须来自相同施工段已经实际确认的钢筋记录，G120 的证据不能在 G12 核销"
            )

        now = datetime.now()
        vstart = parse_dt(values.get("有效期起")) or now
        vend = parse_dt(values.get("有效期止")) or vstart + timedelta(hours=24)
        if vend < vstart:
            return None, "放行有效期止早于有效期起，请核对有效期"

        receipt_no = str(values.get("回执编号") or "").strip()
        rows = store.rows(self.MODULE)
        if receipt_no and any(
            str(row.get("回执编号") or "").strip() == receipt_no for row in rows
        ):
            return None, f"回执编号 {receipt_no} 已存在；回执编号必须唯一且可找回"

        new_id = max((int(row.get("id", 0)) for row in rows), default=0) + 1
        if not receipt_no:
            receipt_no = f"FX-{segment}-{rebar.get('登记编号')}-{new_id:03d}"

        receipt = {
            "id": new_id,
            "status": "已签发",
            "pending": False,
            "abnormal": False,
            "回执编号": receipt_no,
            "施工段": segment,
            "钢筋编号": str(rebar.get("登记编号") or ""),
            "钢筋验收ID": rebar.get("id"),
            "钢筋状态快照": rebar.get("status"),
            "验收部位": rebar.get("验收部位") or "",
            "签发时间": fmt_dt(now),
            "有效期起": fmt_dt(vstart),
            "有效期止": fmt_dt(vend),
            "监理签发人": str(values.get("监理签发人") or "监理工程师").strip(),
            "浇筑员签收人": str(values.get("浇筑员签收人") or "").strip(),
            "回执状态": RECEIPT_ACTIVE,
            "拟用浇筑ID": values.get("拟用浇筑ID") if values.get("拟用浇筑ID") else None,
            "核销浇筑ID": None,
            "核销浇筑编号": None,
            "核销方式": None,
            "首盘时点": None,
            "监理签认": None,
            "浇筑员签认": None,
            "签认部位": None,
            "当班浇筑记录编号": None,
            "补录时间": None,
            "历史补件": False,
            "核销证据": None,
            "负责人": str(values.get("负责人") or values.get("监理签发人") or "").strip(),
            "附注": str(values.get("附注") or "").strip(),
        }
        rows.append(receipt)
        return receipt, (
            f"放行回执 {receipt_no} 已签发并持久留存：施工段 {segment}，"
            f"依据钢筋验收 {receipt['钢筋编号']}（已确认），有效期 {receipt['有效期起']} 至 "
            f"{receipt['有效期止']}，可按回执编号/施工段随时找回"
        )

    # ------------------------------------------------------------ 开工/补录
    def start_pour(self, payload: dict[str, Any]):
        with store.edit_many(self.MODULE, "concrete", "rebar"):
            return self._start_pour(payload)

    def backfill_first_pour(self, payload: dict[str, Any]):
        with store.edit_many(self.MODULE, "concrete", "rebar"):
            return self._backfill(payload)

    def _resolve_workflow(self, payload: dict[str, Any]):
        """定位浇筑记录与原回执，并做两页共用的前置校验。返回 (concrete, receipt, error)。"""
        concrete = self._find_concrete(
            payload.get("concrete_id") or payload.get("浇筑记录ID") or payload.get("浇筑ID")
        )
        if concrete is None:
            return None, None, "找不到砼浇筑记录：请先在砼浇筑记录中登记该笔浇筑"

        receipt = self._find_receipt(
            receipt_id=payload.get("receipt_id") or payload.get("回执ID"),
            receipt_no=(
                payload.get("回执编号")
                or payload.get("原放行号")
                or payload.get("放行号")
            ),
        )
        if receipt is None:
            return concrete, None, (
                "找不到放行回执：浇筑员开工时必须交出监理签发的钢筋浇筑放行回执，"
                "可在放行办理台账按回执编号找回"
            )

        c_segment = segment_of(concrete, "施工段", "浇筑部位")
        r_segment = segment_of(receipt, "施工段")
        if c_segment != r_segment:
            return concrete, receipt, (
                f"施工段不匹配，禁止跨段核销：回执 {receipt.get('回执编号')} 属于施工段"
                f"「{r_segment}」（钢筋 {receipt.get('钢筋编号')}），浇筑记录 "
                f"{concrete.get('登记编号')} 的部位/施工段为「{c_segment}」；"
                f"{r_segment} 的证据不能在 {c_segment} 核销"
            )

        # 同一浇筑已用同一回执办理过 → 幂等返回原结果
        existing = concrete.get("放行证据")
        if (
            existing
            and str(existing.get("原放行号") or "").strip()
            == str(receipt.get("回执编号") or "").strip()
        ):
            return concrete, receipt, "__IDEMPOTENT__"

        # 同一浇筑已用别的回执开工 → 不得再核销一次
        if concrete.get("开工状态") == "已开工" and concrete.get("原放行号"):
            if str(concrete.get("原放行号")).strip() != str(receipt.get("回执编号")).strip():
                return concrete, receipt, (
                    f"浇筑记录 {concrete.get('登记编号')} 已凭原放行号 "
                    f"{concrete.get('原放行号')} 核销开工，不能再用回执 "
                    f"{receipt.get('回执编号')} 重复办理同一笔开工"
                )

        # 一张回执只能核销一笔浇筑
        if receipt.get("回执状态") == RECEIPT_REDEEMED and receipt.get("核销浇筑ID") not in (
            None,
            concrete.get("id"),
        ):
            return concrete, receipt, (
                f"回执 {receipt.get('回执编号')} 已核销给浇筑记录 "
                f"{receipt.get('核销浇筑编号') or receipt.get('核销浇筑ID')}，"
                "同一张放行回执只能核销一次开工"
            )

        return concrete, receipt, None

    def _rebar_for_receipt(self, receipt: dict[str, Any]) -> dict[str, Any] | None:
        return self._find_rebar(
            rebar_id=receipt.get("钢筋验收ID"),
            rebar_no=receipt.get("钢筋编号"),
        )

    def _apply_redemption(
        self,
        *,
        receipt: dict[str, Any],
        concrete: dict[str, Any],
        rebar: dict[str, Any] | None,
        mode: str,
        place_dt: datetime,
        supervisor: str,
        pourer: str,
        location: str,
        shift_no: str,
        evidence_note: str,
        now: datetime,
    ) -> dict[str, Any]:
        place_str = fmt_dt(place_dt)
        evidence = {
            "方式": mode,
            "原放行号": str(receipt.get("回执编号") or ""),
            "原钢筋编号": str(receipt.get("钢筋编号") or ""),
            "施工段": receipt.get("施工段") or "",
            "首盘时点": place_str,
            "签认部位": location or str(concrete.get("浇筑部位") or ""),
            "监理签认": supervisor,
            "浇筑员签认": pourer,
            "当班浇筑记录编号": shift_no or None,
            "办理时间": fmt_dt(now),
            "证据说明": evidence_note,
        }

        receipt["回执状态"] = RECEIPT_REDEEMED
        receipt["status"] = "已核销"
        receipt["pending"] = False
        receipt["abnormal"] = False
        receipt["核销浇筑ID"] = concrete.get("id")
        receipt["核销浇筑编号"] = concrete.get("登记编号") or f"CONC-{concrete.get('id')}"
        receipt["核销方式"] = mode
        receipt["首盘时点"] = place_str
        receipt["监理签认"] = supervisor or None
        receipt["浇筑员签认"] = pourer or None
        receipt["签认部位"] = evidence["签认部位"]
        receipt["当班浇筑记录编号"] = shift_no or None
        receipt["补录时间"] = fmt_dt(now) if mode == MODE_BACKFILL else receipt.get("补录时间")
        receipt["历史补件"] = mode == MODE_BACKFILL
        receipt["核销证据"] = evidence

        concrete["施工段"] = receipt.get("施工段") or concrete.get("施工段") or ""
        concrete["status"] = "已确认"
        concrete["pending"] = False
        concrete["abnormal"] = False
        concrete["开工状态"] = "已开工"
        concrete["原放行号"] = evidence["原放行号"]
        concrete["钢筋编号"] = evidence["原钢筋编号"]
        concrete["放行核销方式"] = mode
        concrete["首盘时点"] = place_str
        concrete["监理签认"] = supervisor or None
        concrete["浇筑员签认"] = pourer or None
        concrete["签认部位"] = evidence["签认部位"]
        concrete["当班浇筑记录编号"] = shift_no or concrete.get("当班浇筑记录编号") or None
        if mode == MODE_BACKFILL:
            concrete["补录时间"] = fmt_dt(now)
        concrete["放行证据"] = evidence

        if rebar is not None:
            rebar["首盘实办"] = {
                "施工段": evidence["施工段"],
                "原钢筋编号": evidence["原钢筋编号"],
                "原放行号": evidence["原放行号"],
                "浇筑记录ID": concrete.get("id"),
                "浇筑记录编号": concrete.get("登记编号"),
                "首盘时点": place_str,
                "签认部位": evidence["签认部位"],
                "监理签认": supervisor,
                "浇筑员签认": pourer,
                "当班浇筑记录编号": shift_no or None,
                "办理方式": mode,
                "同步时间": fmt_dt(now),
            }
            if mode == MODE_BACKFILL:
                # R10 即使已被退回，其真实开工事实仍转入历史补件，不按线上退回丢弃
                rebar["历史补件"] = True
                rebar["补件状态"] = "历史补件"
            else:
                rebar["补件状态"] = rebar.get("补件状态") or "首盘实办已同步"

        return evidence

    def _check_window(self, receipt: dict[str, Any], place_dt: datetime) -> str | None:
        start = parse_dt(receipt.get("有效期起"))
        end = parse_dt(receipt.get("有效期止"))
        if start is not None and place_dt < start:
            return (
                f"实际入模时点 {fmt_dt(place_dt)} 早于原放行有效期起 "
                f"{receipt.get('有效期起')}，不能按该回执查实首盘"
            )
        if end is not None and place_dt > end:
            return (
                f"实际入模时点 {fmt_dt(place_dt)} 晚于原放行有效期止 "
                f"{receipt.get('有效期止')}；只有首盘发生在原放行有效期内才能补录核销"
            )
        return None

    def _start_pour(self, payload: dict[str, Any]):
        concrete, receipt, error = self._resolve_workflow(payload)
        if concrete is None:
            return None, error
        if error == "__IDEMPOTENT__":
            existing = concrete.get("放行证据") or {}
            return receipt, (
                f"浇筑记录 {concrete.get('登记编号')} 已凭回执 {existing.get('原放行号')} "
                f"办理{existing.get('方式', '开工')}，首盘时点 {existing.get('首盘时点')}；"
                "重复提交只记一次，未重复核销"
            )
        if error:
            return None, error

        # 在线开工要求回执背后的钢筋验收当前仍然有效
        rebar = self._rebar_for_receipt(receipt)
        if rebar is not None and rebar.get("status") != REBAR_CONFIRMED:
            return None, (
                f"放行依据已失效：回执 {receipt.get('回执编号')} 对应的钢筋验收 "
                f"{receipt.get('钢筋编号')} 当前为「{rebar.get('status')}」。"
                "没有实际入模的浇筑不能再用已退回的旧记录办开工，须等接续钢筋记录"
                "（如 R11）确认有效后重新签发回执"
            )

        place_dt = parse_dt(payload.get("实际入模时点") or payload.get("首盘时点")) or datetime.now()
        window_error = self._check_window(receipt, place_dt)
        if window_error:
            return None, window_error

        supervisor = str(
            payload.get("监理签认人") or payload.get("监理签认") or receipt.get("监理签发人") or ""
        ).strip()
        pourer = str(
            payload.get("浇筑员签认人") or payload.get("浇筑员签认") or receipt.get("浇筑员签收人") or ""
        ).strip()
        location = str(payload.get("签认部位") or payload.get("施工部位") or "").strip()
        shift_no = str(payload.get("当班浇筑记录编号") or "").strip()

        self._apply_redemption(
            receipt=receipt,
            concrete=concrete,
            rebar=rebar,
            mode=MODE_START,
            place_dt=place_dt,
            supervisor=supervisor,
            pourer=pourer,
            location=location,
            shift_no=shift_no,
            evidence_note="开工确认时浇筑员交出有效放行回执，系统核销",
            now=datetime.now(),
        )
        return receipt, (
            f"开工确认完成：砼浇筑 {concrete.get('登记编号')} 已凭钢筋浇筑放行回执 "
            f"{receipt.get('回执编号')}（原钢筋 {receipt.get('钢筋编号')}）核销，"
            f"首盘时点 {fmt_dt(place_dt)}，首盘实办结果已同步钢筋验收待办"
        )

    def _backfill(self, payload: dict[str, Any]):
        concrete, receipt, error = self._resolve_workflow(payload)
        if concrete is None:
            return None, error
        if error == "__IDEMPOTENT__":
            existing = concrete.get("放行证据") or {}
            # 重复提交原补录请求：原样返回首次登记的真实证据，不再写任何数据
            return receipt, (
                f"首盘补录已登记，本次重复提交只记一次：原钢筋编号 "
                f"{existing.get('原钢筋编号')}，原放行号 {existing.get('原放行号')}，"
                f"首盘时点 {existing.get('首盘时点')}，监理 {existing.get('监理签认')}、"
                f"浇筑员 {existing.get('浇筑员签认')} 共同签认；未再以 R11 等其他编号核销"
            )
        if error:
            return None, error

        # 补录的核心证据门槛：真实入模时点 + 双方签认 + 部位，缺一不可
        place_dt = parse_dt(payload.get("实际入模时点") or payload.get("首盘时点")
                             or payload.get("首盘时间"))
        if place_dt is None:
            return None, (
                "缺少实际入模时点：只有旧回执、或仅填写一个过去的日期，都不能证明首盘已开工；"
                "请按当班浇筑记录填写真实的实际入模时点"
            )
        supervisor = str(payload.get("监理签认人") or payload.get("监理签认") or "").strip()
        pourer = str(payload.get("浇筑员签认人") or payload.get("浇筑员签认") or "").strip()
        missing = [name for name, value in (("监理", supervisor), ("浇筑员", pourer)) if not value]
        if missing:
            return None, (
                f"现场签认证据不全：缺少{'、'.join(missing)}签认。首盘补录须凭当班浇筑记录上"
                "监理与浇筑员共同签认的部位、实际入模时点和原放行号；只有旧回执或单一日期"
                "不能证明已开工"
            )
        location = str(payload.get("签认部位") or payload.get("施工部位") or "").strip()
        if not location:
            return None, "缺少签认部位：请填写当班浇筑记录上双方共同签认的浇筑部位"

        # 关键判定：首盘必须查实发生在原放行有效期内（即使原钢筋 R10 此后已被退回）
        window_error = self._check_window(receipt, place_dt)
        if window_error:
            return None, window_error

        shift_no = str(payload.get("当班浇筑记录编号") or "").strip()
        rebar = self._rebar_for_receipt(receipt)

        self._apply_redemption(
            receipt=receipt,
            concrete=concrete,
            rebar=rebar,
            mode=MODE_BACKFILL,
            place_dt=place_dt,
            supervisor=supervisor,
            pourer=pourer,
            location=location,
            shift_no=shift_no,
            evidence_note=(
                "网络中断现场先浇，下一班凭当班浇筑记录双方签认补录；"
                "经核验首盘发生在原放行有效期内"
            ),
            now=datetime.now(),
        )

        rebar_hint = ""
        if rebar is not None and rebar.get("status") == REBAR_WITHDRAWN:
            rebar_hint = (
                f"原钢筋记录 {receipt.get('钢筋编号')} 虽已退回，但现场首盘真实发生，"
                "已按实际使用的原回执核销并转入历史补件，不按线上退回丢弃迟到的真实首盘"
            )
        return receipt, (
            f"首盘补录成功：已按监理 {supervisor} 与浇筑员 {pourer} 的现场共同签认查实，"
            f"{concrete.get('施工段') or receipt.get('施工段')} 首盘于 {fmt_dt(place_dt)} "
            f"（原放行有效期内）实际入模；补录核销原放行号 {receipt.get('回执编号')}"
            f"（原钢筋编号 {receipt.get('钢筋编号')}），首盘时点与原编号已保存，"
            f"并同步钢筋验收待办。{rebar_hint}"
        )

    # ------------------------------------------------------------ 通用动作
    def run_action(self, entry_id: int, action: str):
        with store.edit(self.MODULE):
            entry = store.find(self.MODULE, entry_id)
            if entry is None:
                return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
            if action == "作废回执":
                if entry.get("回执状态") != RECEIPT_ACTIVE:
                    return None, (
                        f"回执 {entry.get('回执编号')} 当前为「{entry.get('回执状态')}」，"
                        "已核销/已作废的回执不能重复作废"
                    )
                entry["status"] = "已作废"
                entry["pending"] = False
                entry["abnormal"] = True
                entry["回执状态"] = RECEIPT_VOID
                return entry, f"放行回执 {entry.get('回执编号')} 已作废并留存记录"
            return self._run_action(entry_id, action)
