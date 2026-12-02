"""整改记录领域服务：整改确认前检查关联工序是否已验收，复核结果追踪整改闭环。

新增现场协同能力（不改变原有按钮、拒绝事由与状态标记）：
- 现场签认：班组凭当时有效的工序验收回执录入实际补证；同一笔签认重复提交只落一份实办材料。
- 核对包：撤回联动后，下一班可查现有签认证据、需要重新验收的项和待补材料。
- 复验确认：工序重验通过后凭新确认依据办结；旧签认只作历史证据，不能直接关闭。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.store import store


class RectifyService(BaseModuleService):
    MODULE = "rectify"
    ENTITY = "整改记录"
    OPERATION_TERM = "确认整改"
    LIST_FIELDS = ["整改事项", "责任班组", "整改期限", "复核结果", "登记编号", "负责人", "附注"]
    REQUIRED_FIELDS = ["整改事项", "责任班组", "整改期限"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"确认整改": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]

    def linked_inspections(self, rectify_item: str) -> list[dict[str, Any]]:
        """查找与该整改事项关联的已验收工序。"""
        return [
            row for row in store.rows("inspection")
            if rectify_item in str(row.get("工序名称", ""))
        ]

    def check_transition(
        self, entry: dict[str, Any], action: str, target: str
    ) -> str | None:
        if target != "已确认":
            return None
        linked = self.linked_inspections(str(entry.get("整改事项", "")))
        if not linked:
            return f"未找到「{entry.get('整改事项')}」关联的工序验收记录，无法确认"
        if not any(r.get("status") == "已确认" for r in linked):
            return f"关联工序「{entry.get('整改事项')}」尚未验收，先完成工序验收"
        return None

    # ---- 现场签认与核对 ---------------------------------------------------
    @staticmethod
    def _as_int(value: Any) -> int | None:
        try:
            return int(value)
        except (TypeError, ValueError):
            return None

    def submit_site_signoff(
        self, entry_id: int, payload: dict[str, Any]
    ) -> tuple[dict[str, Any] | None, str]:
        """录入一笔现场签认（实办材料）。

        线上是否办结与现场是否做过补证相互独立：
        - 仅当所依据的工序验收回执当前仍有效（已确认）时才受理，避免使用已撤回验收；
        - 同一签认编号重复提交幂等，只保留一份实办材料记录；
        - 撤回前已受理的签认永久保留，不会因后续撤回而丢失。
        """
        with store.edit(self.MODULE):
            entry = store.find(self.MODULE, entry_id)
            if entry is None:
                return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
            signoff_no = str(payload.get("签认编号", "")).strip()
            if not signoff_no:
                return None, "缺少签认编号，无法受理现场签认"
            evidence = entry.setdefault("现场签认", [])
            duplicate = next(
                (item for item in evidence if item.get("签认编号") == signoff_no), None
            )
            if duplicate is not None:
                # 重复提交不新增实办材料，返回既有记录。
                return entry, f"现场签认「{signoff_no}」已存在，沿用原实办材料记录"
            inspection_id = payload.get("依据验收id")
            parsed_id = self._as_int(inspection_id)
            inspection = (
                store.find("inspection", parsed_id)
                if parsed_id is not None else None
            )
            if inspection is None:
                return None, "未找到所依据的工序验收记录，无法受理现场签认"
            if inspection.get("status") != "已确认":
                return None, (
                    f"依据的工序验收（{inspection.get('登记编号') or inspection['id']}）"
                    "当前未办结，不得作为现场签认依据"
                )
            record = {
                "签认编号": signoff_no,
                "依据验收id": inspection["id"],
                "依据验收编号": inspection.get("登记编号", ""),
                "签认日期": str(payload.get("签认日期", "")).strip(),
                "监理签认人": str(payload.get("监理签认人", "")).strip(),
                "现场说明": str(payload.get("现场说明", "")).strip(),
                "受理时验收状态": inspection.get("status"),
            }
            evidence.append(record)
            entry.setdefault("依据验收id", inspection["id"])
            entry.setdefault("待补材料", [])
            return entry, f"现场签认「{signoff_no}」已保存为实办材料"

    def review_package(self, entry_id: int) -> tuple[dict[str, Any] | None, str]:
        """打开整改核对：现有签认证据、需要重新验收的项、待补材料一并返回。"""
        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
        linked = self.linked_inspections(str(entry.get("整改事项", "")))
        revalidate_items = [
            {
                "验收id": row.get("id"),
                "登记编号": row.get("登记编号", ""),
                "工序名称": row.get("工序名称", ""),
                "当前状态": row.get("status"),
            }
            for row in linked
        ]
        package = {
            "整改id": entry["id"],
            "整改事项": entry.get("整改事项", ""),
            "当前状态": entry.get("status"),
            "现有签认证据": list(entry.get("现场签认", [])),
            "需要重新验收的项": revalidate_items,
            "待补材料": list(entry.get("待补材料", [])),
        }
        return package, "核对清单已生成"

    def confirm_after_reinspection(
        self, entry_id: int, payload: dict[str, Any]
    ) -> tuple[dict[str, Any] | None, str]:
        """工序重验后办理同一整改：必须指明新的有效验收依据。

        旧签认保留为历史证据并标注用途，不能凭旧件直接关闭；
        新确认依据与旧签认用途在回执中都可查清。
        """
        with store.edit(self.MODULE):
            entry = store.find(self.MODULE, entry_id)
            if entry is None:
                return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
            new_id = payload.get("新验收id")
            parsed_id = self._as_int(new_id)
            if parsed_id is None:
                return None, "缺少新验收依据，复验后确认需指明重验通过的工序验收"
            inspection = store.find("inspection", parsed_id)
            if inspection is None:
                return None, "未找到新的工序验收记录，无法确认整改"
            if inspection.get("status") != "已确认":
                return None, "新依据的工序验收尚未办结，不能确认整改"
            # 旧签认不再作为关闭依据，统一标注为历史证据。
            for item in entry.get("现场签认", []):
                item["用途"] = "历史现场证据，不作为本次关闭依据"
            entry["依据验收id"] = inspection["id"]
            entry["新确认依据"] = {
                "验收id": inspection["id"],
                "登记编号": inspection.get("登记编号", ""),
                "工序名称": inspection.get("工序名称", ""),
            }
            self.apply_transition(entry, "确认整改", "已确认")
            new_label = inspection.get("登记编号") or inspection["id"]
            return entry, (
                f"整改已凭重验验收「{new_label}」确认；"
                f"历史签认 {len(entry.get('现场签认', []))} 份留存备查"
            )
