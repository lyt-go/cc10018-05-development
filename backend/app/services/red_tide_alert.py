"""赤潮预警领域服务。

普通状态动作沿用基类骨架；「确认消散」增加解除核验闸门——材料不足两次合格观测
时由解除核验工作流拒绝，这里再兜底拦截任何没有生效受理回执的直接消散。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.services.relief import relief_workflow


class RedTideAlertService(BaseModuleService):
    MODULE = "red_tide_alert"
    ENTITY = "赤潮记录"
    OPERATION_TERM = "上报赤潮"
    LIST_FIELDS = ["发生海域", "优势藻种", "藻密度", "影响面积", "持续天数", "记录人", "发现日期", "备注说明"]
    REQUIRED_FIELDS = ["发生海域", "优势藻种", "藻密度"]
    STATUS_ORDER = ["已发现", "已上报", "持续中", "已消散"]
    ACTION_RULES = {"上报赤潮": "已上报", "更新状态": "持续中", "确认消散": "已消散"}
    NEGATIVE_ACTIONS = []

    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        if action == "确认消散":
            entry = self.get_entry(entry_id)
            if entry is None:
                return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
            # 历史已消散记录允许幂等动作；新的消散流转必须凭受理解除回执。
            if entry.get("status") != "已消散":
                receipt = relief_workflow.active_receipt(entry)
                if receipt is None or receipt.get("结果") != "受理解除":
                    return None, (
                        "赤潮处置不得以不足两次合格观测的材料解除：请先提交解除核验，"
                        "由调查航次复采确认并取得受理解除回执后再办理解除"
                    )
        return super().run_action(entry_id, action)
