"""工序验收领域服务：验收确认前检查前置工序（材料/砼/钢筋），整改联动回写。

撤回联动：撤回工序验收时，把依据该工序办理、尚未办结的整改重新打回待处理；
已实际办结的旧整改回执保留，撤回不追溯历史确认。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.store import store


class InspectionService(BaseModuleService):
    MODULE = "inspection"
    ENTITY = "工序验收"
    OPERATION_TERM = "确认验收"
    LIST_FIELDS = ["工序名称", "验收日期", "验收结果", "验收人员", "登记编号", "负责人", "附注"]
    REQUIRED_FIELDS = ["工序名称", "验收日期", "验收结果"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"确认验收": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]

    def _check_preconditions(self, entry: dict[str, Any]) -> tuple[bool, str]:
        """确认验收前检查：该施工部位的材料是否已进场确认、砼浇筑是否完成。"""
        site = entry.get("施工部位") or entry.get("验收部位") or entry.get("工序名称", "")
        issues = []
        # 材料进场检查
        in_rows = store.rows("material_in")
        if not any(
            r.get("status") == "已确认"
            for r in in_rows
        ):
            issues.append("暂无已确认进场材料")
        # 砼浇筑检查
        concrete_rows = store.rows("concrete")
        concrete_done = any(
            r.get("status") == "已确认" and site in str(r.get("浇筑部位", ""))
            for r in concrete_rows
        )
        if not concrete_done:
            issues.append("该部位砼浇筑未确认")
        # 钢筋验收检查
        rebar_rows = store.rows("rebar")
        rebar_done = any(
            r.get("status") == "已确认"
            for r in rebar_rows
        )
        if issues:
            return False, "；".join(issues)
        return True, "前置检查通过"

    def check_transition(
        self, entry: dict[str, Any], action: str, target: str
    ) -> str | None:
        if target == "已确认":
            ok, msg = self._check_preconditions(entry)
            if not ok:
                return f"前置条件不满足：{msg}"
        return None

    def _run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        entry, message = super()._run_action(entry_id, action)
        if entry is not None and action == "撤回记录":
            # 工序撤回结果同步到整改待办：仅打回尚未办结的整改，已办结回执保留。
            self._sync_withdraw_to_rectify(entry_id)
        return entry, message

    def _sync_withdraw_to_rectify(self, inspection_id: int) -> None:
        """撤回 P4 后，把引用该验收且未办结的整改重新置为待处理。"""
        inspection = store.find(self.MODULE, inspection_id)
        with store.edit("rectify"):
            for row in store.rows("rectify"):
                if row.get("status") in ("已确认", "已撤回"):
                    # 已实际办结的旧回执保留，撤回不追溯历史确认。
                    continue
                linked = self._rectify_depends_on(row, inspection)
                if not linked:
                    continue
                row["status"] = "待确认"
                row["pending"] = True
                row["abnormal"] = True
                row["核对要求"] = self._review_requirements(row)

    @staticmethod
    def _rectify_depends_on(
        rectify_row: dict[str, Any], inspection: dict[str, Any]
    ) -> bool:
        """整改是否依赖该工序验收：显式依据或工序名称关联，命中其一即联动。"""
        if rectify_row.get("依据验收id") == inspection["id"]:
            return True
        item = str(rectify_row.get("整改事项", ""))
        return bool(item) and item in str(inspection.get("工序名称", ""))

    @staticmethod
    def _review_requirements(row: dict[str, Any]) -> dict[str, Any]:
        """下一班核对清单：现有签认证据、需要重新验收的项、待补材料。"""
        return {
            "现有签认证据": list(row.get("现场签认", [])),
            "需要重新验收的项": [row.get("整改事项", "")],
            "待补材料": list(row.get("待补材料", [])),
        }
