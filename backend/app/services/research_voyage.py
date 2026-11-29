"""调查航次领域服务。

「确认出航」除了通用状态流转，还要把航次承载的赤潮复采项标记为已确认，并预置
安全任务。未受理的解除动作不会撤掉这些任务；解除受理后只补写安排处置结果，已
确认的安全任务原样保留。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.services.relief import now_text


class ResearchVoyageService(BaseModuleService):
    MODULE = "research_voyage"
    ENTITY = "航次档案"
    OPERATION_TERM = "确认出航"
    LIST_FIELDS = ["航次编号", "调查海域", "起止日期", "调查目标", "参与人员", "船舶名称", "航次状态", "备注说明"]
    REQUIRED_FIELDS = ["航次编号", "调查海域", "起止日期"]
    STATUS_ORDER = ["策划中", "已确认", "执行中", "已完成"]
    ACTION_RULES = {"确认出航": "已确认", "开始执行": "执行中", "完成航次": "已完成"}
    NEGATIVE_ACTIONS = []

    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        entry, message = super().run_action(entry_id, action)
        if entry is None:
            return entry, message
        if action == "确认出航":
            for item in entry.get("复采安排", []):
                if item.get("领取状态") in (None, "待领取"):
                    item["领取状态"] = "已确认"
            tasks = entry.setdefault("安全任务", [])
            if not any(task.get("类型") == "出航安全确认" for task in tasks):
                tasks.append({
                    "类型": "出航安全确认",
                    "内容": "出航前安全装备与海况核查",
                    "确认时间": now_text(),
                })
            message = (
                f"{self.ENTITY}已{action}，承载的赤潮复采项已确认，"
                "未受理的解除动作不得撤销本次复采与安全任务"
            )
        return entry, message
