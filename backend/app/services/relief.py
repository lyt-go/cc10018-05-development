"""赤潮解除核验工作流。

业务规则（来自值班制度）：

- 解除赤潮处置必须凭同一海域、两个不同日期的低藻密度合格观测；重复提交同一次
  采样（同一观测日期）只计一次，缺一个日期就继续保留处置。
- 值班员提交「解除核验」时同步给出复采安排，由调查航次承接为可领取的复采项；
  未受理的解除动作不得撤掉已经确认出航的复采。
- 受理/不予受理都会生成不可变处理回执；事后补录或更正观测只新增观测记录，绝不
  回改旧回执。同一时点每个赤潮记录只保留一份生效回执（``生效回执编号`` 指向它）。
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from app.store import store

# 低于该藻密度（个/升）视为低藻密度合格观测
LOW_DENSITY_LIMIT = 10000.0

RED_TIDE_MODULE = "red_tide_alert"
VOYAGE_MODULE = "research_voyage"


def now_text() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class ReliefWorkflowService:
    """赤潮解除核验的全部领域判断，路由层只做参数转发。"""

    # ------------------------------------------------------------------ 读取
    def _red_tide(self, rt_id: int) -> dict[str, Any] | None:
        return store.find(RED_TIDE_MODULE, rt_id)

    def _observations(self, entry: dict[str, Any]) -> list[dict[str, Any]]:
        return entry.setdefault("解除观测", [])

    def _requests(self, entry: dict[str, Any]) -> list[dict[str, Any]]:
        return entry.setdefault("解除核验请求", [])

    def _receipts(self, entry: dict[str, Any]) -> list[dict[str, Any]]:
        return entry.setdefault("解除回执", [])

    def _find_request(self, request_id: str) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
        for entry in store.rows(RED_TIDE_MODULE):
            for request in entry.get("解除核验请求", []):
                if request.get("请求编号") == request_id:
                    return entry, request
        return None, None

    def qualified_observations(self, entry: dict[str, Any]) -> list[dict[str, Any]]:
        """合格观测：同海域、低藻密度、且未被后续更正替换。"""
        return [
            obs for obs in self._observations(entry)
            if obs.get("合格") and not obs.get("已更正")
        ]

    def qualified_dates(self, entry: dict[str, Any]) -> list[str]:
        """合格观测覆盖的不同日期（同日期重复采样只计一次）。"""
        return sorted({obs["观测日期"] for obs in self.qualified_observations(entry)})

    def active_receipt(self, entry: dict[str, Any]) -> dict[str, Any] | None:
        active_id = entry.get("生效回执编号")
        if not active_id:
            return None
        for receipt in self._receipts(entry):
            if receipt.get("回执编号") == active_id:
                return receipt
        return None

    def case_view(self, rt_id: int) -> dict[str, Any] | None:
        entry = self._red_tide(rt_id)
        if entry is None:
            return None
        return {
            "赤潮记录": {
                "id": entry["id"],
                "发生海域": entry.get("发生海域"),
                "优势藻种": entry.get("优势藻种"),
                "status": entry.get("status"),
            },
            "观测列表": self._observations(entry),
            "合格观测日期": self.qualified_dates(entry),
            "核验请求": self._requests(entry),
            "回执列表": self._receipts(entry),
            "生效回执编号": entry.get("生效回执编号"),
            "复采安排": entry.get("复采安排"),
        }

    # ------------------------------------------------------------------ 观测
    def add_observation(
        self,
        rt_id: int,
        *,
        observe_date: str,
        density_text: str,
        sea_area: str | None = None,
        observer: str | None = None,
    ) -> tuple[dict[str, Any] | None, str, dict[str, Any] | None]:
        entry = self._red_tide(rt_id)
        if entry is None:
            return None, f"赤潮记录 {rt_id} 不存在或已归档", None
        observe_date = (observe_date or "").strip()
        if not observe_date:
            return None, "观测日期为必填项", None
        try:
            density = float(str(density_text).strip())
        except (TypeError, ValueError):
            return None, f"藻密度「{density_text}」无法解析为数值", None
        area = (sea_area or entry.get("发生海域") or "").strip()
        if area != entry.get("发生海域"):
            return None, (
                f"观测海域「{area}」与赤潮发生海域「{entry.get('发生海域')}」不一致，"
                "解除核验只接受同一海域的观测"
            ), None

        observations = self._observations(entry)
        obs_id = max((int(item.get("id", 0)) for item in observations), default=0) + 1
        qualified = density <= LOW_DENSITY_LIMIT
        duplicate = any(
            item.get("观测日期") == observe_date and not item.get("已更正")
            for item in observations
        )
        record = {
            "id": obs_id,
            "观测日期": observe_date,
            "观测海域": area,
            "藻密度": str(density_text).strip(),
            "合格": qualified,
            "已更正": False,
            "观测人": (observer or "").strip(),
            "录入时间": now_text(),
        }
        observations.append(record)

        dates = self.qualified_dates(entry)
        if duplicate and qualified:
            tail = f"该日期已有观测，重复提交只计一次；当前合格观测覆盖 {len(dates)} 个不同日期"
        elif qualified:
            tail = f"观测合格，当前合格观测覆盖 {len(dates)} 个不同日期"
        else:
            tail = (
                f"藻密度 {density:g} 高于低藻密度限值 {LOW_DENSITY_LIMIT:g}，"
                "本次观测不作为解除依据"
            )
        return entry, f"观测已录入（{observe_date}）。{tail}", record

    def correct_observation(
        self,
        rt_id: int,
        obs_id: int,
        *,
        new_density_text: str,
        note: str | None = None,
    ) -> tuple[dict[str, Any] | None, str]:
        entry = self._red_tide(rt_id)
        if entry is None:
            return None, f"赤潮记录 {rt_id} 不存在或已归档"
        target = next(
            (item for item in self._observations(entry) if int(item.get("id", 0)) == obs_id),
            None,
        )
        if target is None:
            return None, f"观测记录 {obs_id} 不存在"
        if target.get("已更正"):
            return None, f"观测记录 {obs_id} 已被更正，不能重复更正"
        try:
            new_density = float(str(new_density_text).strip())
        except (TypeError, ValueError):
            return None, f"更正藻密度「{new_density_text}」无法解析为数值"

        target["已更正"] = True
        target["更正说明"] = (note or "").strip() or "现场迟到报告更正"
        target["更正时间"] = now_text()

        observations = self._observations(entry)
        new_id = max((int(item.get("id", 0)) for item in observations), default=0) + 1
        corrected = {
            "id": new_id,
            "观测日期": target["观测日期"],
            "观测海域": target["观测海域"],
            "藻密度": str(new_density_text).strip(),
            "合格": new_density <= LOW_DENSITY_LIMIT,
            "已更正": False,
            "更正自": obs_id,
            "观测人": target.get("观测人", ""),
            "录入时间": now_text(),
        }
        observations.append(corrected)

        before_receipt = self.active_receipt(entry)
        message = (
            f"观测 {obs_id} 已按迟到报告更正为藻密度 {new_density:g}，"
            f"当前合格观测覆盖 {len(self.qualified_dates(entry))} 个不同日期"
        )
        if before_receipt is not None:
            # 回执是受理时点的不可变快照，事后更正不得回改。
            message += f"；生效回执 {before_receipt['回执编号']} 保持原样不变"
        return entry, message

    # ------------------------------------------------------------------ 复采安排
    def _next_voyage_id(self) -> int:
        rows = store.rows(VOYAGE_MODULE)
        return max((int(row.get("id", 0)) for row in rows), default=0) + 1

    def _ensure_voyage(self, entry: dict[str, Any], request_id: str, plan_date: str) -> dict[str, Any]:
        """为复采安排找到承接航次；已有同赤潮复采项则沿用，不重复造船、不撤旧任务。"""
        rt_id = int(entry["id"])
        for voyage in store.rows(VOYAGE_MODULE):
            for item in voyage.get("复采安排", []):
                if int(item.get("赤潮记录", 0)) == rt_id:
                    item["请求编号"] = request_id
                    item["计划复采日期"] = plan_date
                    item["处置结果"] = None
                    # 已确认出航/安全任务不在此清除，待受理结论出来再写处置结果。
                    return voyage

        voyage_id = self._next_voyage_id()
        voyage = {
            "id": voyage_id,
            "status": "策划中",
            "pending": True,
            "abnormal": False,
            "航次编号": f"RT-RELIEF-{rt_id}",
            "调查海域": entry.get("发生海域"),
            "起止日期": plan_date,
            "调查目标": f"赤潮复采核验（赤潮记录#{rt_id}）",
            "参与人员": "",
            "船舶名称": "",
            "航次状态": "策划中",
            "备注说明": "由解除核验自动关联的复采航次，可在航次列表领取",
            "复采安排": [],
            "安全任务": [],
        }
        store.rows(VOYAGE_MODULE).append(voyage)
        return voyage

    def submit_request(
        self,
        rt_id: int,
        *,
        plan_date: str | None = None,
        submitter: str | None = None,
        remark: str | None = None,
    ) -> tuple[dict[str, Any] | None, str]:
        entry = self._red_tide(rt_id)
        if entry is None:
            return None, f"赤潮记录 {rt_id} 不存在或已归档"
        requests = self._requests(entry)
        pending = [item for item in requests if item.get("状态") == "待核验"]
        if pending:
            return entry, (
                f"解除核验请求 {pending[0]['请求编号']} 仍待核验，"
                "原复采安排与航次任务保留，不重复提交"
            )

        seq = len(requests) + 1
        request_id = f"RR-REQ-{rt_id}-{seq}"
        plan_date = (plan_date or "").strip()
        voyage = self._ensure_voyage(entry, request_id, plan_date)

        request = {
            "请求编号": request_id,
            "赤潮记录": rt_id,
            "状态": "待核验",
            "提交人": (submitter or "值班员").strip() or "值班员",
            "提交时间": now_text(),
            "计划复采日期": plan_date,
            "关联航次编号": voyage.get("航次编号"),
            "关联航次id": voyage.get("id"),
            "备注": (remark or "").strip(),
            "回执编号": None,
        }
        requests.append(request)

        entry["复采安排"] = {
            "请求编号": request_id,
            "航次id": voyage["id"],
            "航次编号": voyage["航次编号"],
            "计划复采日期": plan_date,
            "状态": "待复采",
            "处置结果": None,
        }
        item = {
            "赤潮记录": rt_id,
            "发生海域": entry.get("发生海域"),
            "请求编号": request_id,
            "计划复采日期": plan_date,
            "领取状态": "待领取",
            "处置结果": None,
        }
        voyage.setdefault("复采安排", []).append(item)

        dates = self.qualified_dates(entry)
        missing = max(0, 2 - len(dates))
        tail = (
            "观测材料已满足两个不同日期要求，等待受理核验"
            if missing == 0
            else f"合格观测仅覆盖 {len(dates)} 个不同日期，还差 {missing} 个日期，受理前赤潮继续处置"
        )
        return entry, (
            f"解除核验请求 {request_id} 已提交，复采安排已关联航次 {voyage['航次编号']}。{tail}"
        )

    # ------------------------------------------------------------------ 受理
    def review_request(
        self,
        request_id: str,
        *,
        decision: str,
        reviewer: str | None = None,
        opinion: str | None = None,
    ) -> tuple[dict[str, Any] | None, str]:
        entry, request = self._find_request(request_id)
        if request is None:
            return None, f"解除核验请求 {request_id} 不存在"
        if request.get("状态") != "待核验":
            return None, f"请求 {request_id} 已办结（{request.get('状态')}），不能重复受理"
        if decision not in ("受理", "不予受理"):
            return None, "受理结论只能是「受理」或「不予受理」"

        dates = self.qualified_dates(entry)
        if decision == "受理" and len(dates) < 2:
            return None, (
                f"受理解除被拦截：合格低藻密度观测仅覆盖 {len(dates)} 个不同日期，"
                "须同一海域两个不同日期各一次合格观测；赤潮保留处置，复采继续进行"
            )

        result = "受理解除" if decision == "受理" else "不予受理"
        receipts = self._receipts(entry)
        receipt_id = f"RR-{entry['id']}-{len(receipts) + 1}"
        # 回执是快照：受理当时的观测依据整体固化，之后补录/更正不再影响它。
        basis = [
            {
                "观测日期": obs["观测日期"],
                "观测海域": obs["观测海域"],
                "藻密度": obs["藻密度"],
                "观测记录id": obs["id"],
            }
            for obs in self.qualified_observations(entry)
        ]
        receipt = {
            "回执编号": receipt_id,
            "赤潮记录": int(entry["id"]),
            "结果": result,
            "依据观测": basis,
            "合格观测日期": dates,
            "合格观测日期数": len(dates),
            "请求编号": request_id,
            "关联航次编号": request.get("关联航次编号"),
            "核验人": (reviewer or "核验负责人").strip() or "核验负责人",
            "核验时间": now_text(),
            "意见": (opinion or "").strip(),
        }
        receipts.append(receipt)
        # 同一时点只保留一个生效结果：切换指针，旧回执原样留在历史里。
        entry["生效回执编号"] = receipt_id

        request["状态"] = result
        request["回执编号"] = receipt_id
        request["核验人"] = receipt["核验人"]
        request["核验时间"] = receipt["核验时间"]
        request["意见"] = receipt["意见"]

        plan = entry.get("复采安排")
        voyage = store.find(VOYAGE_MODULE, int(request.get("关联航次id", 0)))
        if result == "受理解除":
            entry["status"] = "已消散"
            entry["pending"] = False
            entry["abnormal"] = False
            plan_text = f"解除已受理（回执 {receipt_id}），复采终止"
            if plan is not None:
                plan["状态"] = "复采终止"
                plan["处置结果"] = plan_text
        else:
            plan_text = f"解除不予受理（回执 {receipt_id}），复采继续进行"
            if plan is not None:
                plan["处置结果"] = plan_text
        if voyage is not None:
            for item in voyage.get("复采安排", []):
                if item.get("请求编号") == request_id or (
                    int(item.get("赤潮记录", 0)) == int(entry["id"])
                    and item.get("处置结果") is None
                ):
                    item["处置结果"] = plan_text
                    if result == "受理解除":
                        item["领取状态"] = item.get("领取状态", "待领取")
        return entry, f"请求 {request_id} 已{decision}，处理回执 {receipt_id} 已生效"

    # ------------------------------------------------------------------ 航次确认页
    def voyage_confirmation(self, voyage_id: int) -> dict[str, Any] | None:
        voyage = store.find(VOYAGE_MODULE, voyage_id)
        if voyage is None:
            return None
        tasks: list[dict[str, Any]] = []
        for item in voyage.get("复采安排", []):
            rt_id = int(item.get("赤潮记录", 0))
            entry = self._red_tide(rt_id)
            if entry is None:
                continue
            request = next(
                (r for r in entry.get("解除核验请求", [])
                 if r.get("请求编号") == item.get("请求编号")),
                None,
            )
            receipt = self.active_receipt(entry)
            dates = self.qualified_dates(entry)
            ready = len(dates) >= 2
            accepted = receipt is not None and receipt.get("结果") == "受理解除"
            if accepted:
                decision = "终止复采"
                hint = "解除已受理并生效，本次复采终止，复采安排可办结"
            elif receipt is not None and receipt.get("结果") == "不予受理":
                decision = "继续进行"
                hint = "解除未受理，本次复采继续进行；若现场实测仍异常需重排后续航次"
            else:
                decision = "继续进行"
                hint = (
                    "解除核验尚待受理，本次复采照常进行，不随未受理动作撤销"
                    + ("；观测材料已齐，安排可办理解除" if ready else
                       "；合格观测不足两个不同日期，需等待确认或补测后再受理")
                )
            tasks.append({
                "赤潮记录": rt_id,
                "发生海域": entry.get("发生海域"),
                "优势藻种": entry.get("优势藻种"),
                "请求编号": item.get("请求编号"),
                "请求状态": request.get("状态") if request else None,
                "计划复采日期": item.get("计划复采日期"),
                "领取状态": item.get("领取状态"),
                "处置结果": item.get("处置结果"),
                "合格观测日期": dates,
                "合格观测日期数": len(dates),
                "核验就绪": ready,
                "复采判定": decision,
                "处置提示": hint,
                "生效回执": receipt,
            })
        return {
            "航次id": voyage["id"],
            "航次编号": voyage.get("航次编号"),
            "调查海域": voyage.get("调查海域"),
            "航次状态": voyage.get("status"),
            "复采任务": tasks,
            "安全任务": voyage.get("安全任务", []),
        }


relief_workflow = ReliefWorkflowService()
