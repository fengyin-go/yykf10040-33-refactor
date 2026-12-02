"""模块服务基类：共享查询、登记、动作和统计骨架，业务差异留在各模块文件。"""
from __future__ import annotations

from typing import Any

from app.store import store


class BaseModuleService:
    MODULE = ""
    ENTITY = ""
    LIST_FIELDS: list[str] = []
    REQUIRED_FIELDS: list[str] = []
    STATUS_ORDER: list[str] = []
    ACTION_RULES: dict[str, str] = {}
    NEGATIVE_ACTIONS: list[str] = []
    ACTION_HOLD = None

    # ---- 查询 -------------------------------------------------------------
    def list_entries(
        self,
        *,
        filters: dict[str, str] | None = None,
        keyword: str | None = None,
        status: str | None = None,
        page: int = 1,
        size: int = 20,
    ) -> tuple[list[dict[str, Any]], int]:
        rows = list(store.rows(self.MODULE))
        for field, expected in (filters or {}).items():
            if field in self.LIST_FIELDS:
                rows = [
                    row for row in rows
                    if expected.casefold() in str(row.get(field, "")).casefold()
                ]
        if keyword and self.LIST_FIELDS:
            field = self.LIST_FIELDS[0]
            rows = [row for row in rows if keyword.casefold() in str(row.get(field, "")).casefold()]
        if status:
            rows = [row for row in rows if row.get("status") == status]
        total = len(rows)
        start = (page - 1) * size
        return rows[start:start + size], total

    def get_entry(self, entry_id: int) -> dict[str, Any] | None:
        return store.find(self.MODULE, entry_id)

    # ---- 登记 -------------------------------------------------------------
    def create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        with store.edit(self.MODULE):
            return self._create_entry(values)

    def _create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        missing = [
            field for field in self.REQUIRED_FIELDS
            if not str(values.get(field) or "").strip()
        ]
        if missing:
            return None, missing
        rows = store.rows(self.MODULE)
        entry = {"id": max((int(row.get("id", 0)) for row in rows), default=0) + 1}
        entry.update({field: values.get(field) for field in self.LIST_FIELDS})
        entry["status"] = self.STATUS_ORDER[0]
        entry["pending"] = True
        entry["abnormal"] = False
        rows.append(entry)
        return entry, []

    # ---- 动作 -------------------------------------------------------------
    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        with store.edit(self.MODULE):
            return self._run_action(entry_id, action)

    def resolve_action(self, action: str) -> str | None:
        """动作名 -> 目标状态；未登记动作返回 None。"""
        return self.ACTION_RULES.get(action)

    def apply_transition(
        self, entry: dict[str, Any], action: str, target: str
    ) -> dict[str, Any]:
        """统一的状态转换写法：目标状态、待处理标记与异常标记一处落写。

        终态（已确认及 STATUS_ORDER 最后一个状态）不再待处理；
        负面动作（撤回记录）置异常标记，其余动作清除异常标记。
        """
        entry["status"] = target
        entry["pending"] = target not in ("已确认", self.STATUS_ORDER[-1])
        entry["abnormal"] = action in self.NEGATIVE_ACTIONS
        return entry

    def action_receipt(self, action: str) -> str:
        """统一的动作回执文案。"""
        return f"{self.ENTITY}已{action}"

    def check_hold(self, entry: dict[str, Any], action: str) -> str | None:
        """模块配置的存量拦截（ACTION_HOLD），命中时返回拒绝事由。"""
        hold = self.ACTION_HOLD
        if not hold or action != hold["action"]:
            return None
        field = hold["match_field"]
        if not entry.get(field):
            return f"缺少{field}，无法核验"
        if any(
            row.get(field) == entry[field] and row["status"] == hold["source_status"]
            for row in store.rows(hold["source"])
        ):
            return hold["message"]
        return None

    def check_transition(
        self, entry: dict[str, Any], action: str, target: str
    ) -> str | None:
        """子类覆盖的业务前置校验；返回 None 表示放行，否则为拒绝事由。"""
        return None

    def _run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
        target = self.resolve_action(action)
        if target is None:
            return None, f"动作「{action}」不属于{self.MODULE}可执行范围"
        hold_message = self.check_hold(entry, action)
        if hold_message is not None:
            return None, hold_message
        reject_message = self.check_transition(entry, action, target)
        if reject_message is not None:
            return None, reject_message
        self.apply_transition(entry, action, target)
        return entry, self.action_receipt(action)

    # ---- 统计 -------------------------------------------------------------
    def domain_snapshot(self) -> dict[str, Any]:
        """返回本模块的状态统计与业务对象，供其他模块读取。"""
        rows = store.rows(self.MODULE)
        by_status = {
            status: sum(1 for row in rows if row.get("status") == status)
            for status in self.STATUS_ORDER
        }
        return {
            "module": self.MODULE,
            "entity": self.ENTITY,
            "artifact": f"{self.ENTITY}状态记录",
            "count": len(rows),
            "by_status": by_status,
            "abnormal": sum(1 for row in rows if row.get("abnormal")),
        }
