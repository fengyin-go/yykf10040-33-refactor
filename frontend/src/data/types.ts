/** 工作台的记录、分页结果与操作回执。 */

export type EntryRow = {
  id: number
  status: string
  pending: boolean
  abnormal: boolean
  // 协同场景会携带签认列表、核对要求等结构化字段。
  [field: string]: string | number | boolean | null | unknown[] | Record<string, unknown>
}

export type ModuleMeta = {
  key: string
  name: string
  entity: string
  desc: string
  fields: string[]
  statuses: string[]
  actions: string[]
  actionTargets: Record<string, string>
  hold?: { action: string; source: string; match_field: string; source_status: string; message: string } | null
  metrics: string[]
}

export type PageResult = {
  items: EntryRow[]
  total: number
  page: number
  size: number
}

export type ActionResult = {
  ok: boolean
  message: string
  entry?: EntryRow | null
}

export type SiteSignoff = {
  签认编号: string
  依据验收id: number
  依据验收编号?: string
  签认日期?: string
  监理签认人?: string
  现场说明?: string
  受理时验收状态?: string
  用途?: string
}

export type RevalidateItem = {
  验收id: number
  登记编号: string
  工序名称: string
  当前状态: string
}

export type ReviewPackage = {
  整改id: number
  整改事项: string
  当前状态: string
  现有签认证据: SiteSignoff[]
  需要重新验收的项: RevalidateItem[]
  待补材料: string[]
}

export type ReviewPackageResult = {
  ok: boolean
  message: string
  package: ReviewPackage
}

export type OverviewResult = {
  cards: { label: string; value: number }[]
  modules: { name: string; created: number; pending: number; abnormal: number }[]
}
