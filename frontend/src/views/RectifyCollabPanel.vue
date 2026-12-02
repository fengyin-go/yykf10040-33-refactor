<template>
  <section class="rectify-board" data-testid="rectify-collab-board">
    <header class="rectify-board-head">
      <h3>整改现场协同</h3>
      <p>
        现场签认按当时有效的验收回执受理；撤回的验收不再作为新依据，
        撤回前已保存的签认不会丢失；复验确认必须指明重验通过的新验收。
      </p>
    </header>

    <p v-if="errorMessage" class="error-text" data-testid="rectify-collab-error">{{ errorMessage }}</p>
    <p v-if="infoMessage" class="info-text" data-testid="rectify-collab-info">{{ infoMessage }}</p>

    <div class="table-scroll">
      <table class="data-table">
        <thead>
          <tr>
            <th>整改事项</th>
            <th>当前状态</th>
            <th>现有签认</th>
            <th>现场协同动作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in rows" :key="String(row.id)" :data-testid="`collab-row-${row.id}`">
            <td>{{ row['整改事项'] }}</td>
            <td>{{ row.status }}</td>
            <td>{{ signoffCount(row) }} 份</td>
            <td class="row-actions">
              <button
                class="link"
                type="button"
                :data-testid="`collab-signoff-${row.id}`"
                @click="openSignoff(row)"
              >
                现场签认
              </button>
              <button
                class="link"
                type="button"
                :data-testid="`collab-review-${row.id}`"
                @click="openReview(row)"
              >
                打开核对
              </button>
              <button
                class="link"
                type="button"
                :data-testid="`collab-recheck-${row.id}`"
                @click="openRecheck(row)"
              >
                复验确认
              </button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <div v-if="signoffTarget" class="modal-backdrop" data-testid="signoff-modal" @click.self="signoffTarget = null">
      <form class="modal" @submit.prevent="handleSignoff">
        <h3>录入现场签认（整改 #{{ signoffTarget.id }}）</h3>
        <label class="create-field">
          <span>签认编号</span>
          <input v-model="signoffForm.签认编号" data-testid="signoff-no" required />
        </label>
        <label class="create-field">
          <span>依据验收id</span>
          <input v-model.number="signoffForm.依据验收id" data-testid="signoff-inspection" required />
        </label>
        <label class="create-field">
          <span>签认日期</span>
          <input v-model="signoffForm.签认日期" data-testid="signoff-date" />
        </label>
        <label class="create-field">
          <span>监理签认人</span>
          <input v-model="signoffForm.监理签认人" data-testid="signoff-supervisor" />
        </label>
        <label class="create-field">
          <span>现场说明</span>
          <input v-model="signoffForm.现场说明" data-testid="signoff-note" />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="signoffTarget = null">取消</button>
          <button class="btn primary" data-testid="submit-signoff" type="submit" :disabled="submitting">
            {{ submitting ? '提交中…' : '保存实办材料' }}
          </button>
        </div>
      </form>
    </div>

    <div v-if="reviewTarget" class="modal-backdrop" data-testid="review-modal" @click.self="reviewTarget = null">
      <div class="modal">
        <h3>整改核对清单（#{{ reviewTarget.整改id }}）</h3>
        <p><strong>整改事项：</strong>{{ reviewTarget.整改事项 }}</p>
        <p><strong>当前状态：</strong>{{ reviewTarget.当前状态 }}</p>
        <h4>现有签认证据</h4>
        <ul v-if="reviewTarget.现有签认证据.length">
          <li v-for="item in reviewTarget.现有签认证据" :key="item.签认编号">
            {{ item.签认编号 }}｜依据 {{ item.依据验收编号 || item.依据验收id }}
            ｜受理时状态 {{ item.受理时验收状态 }}
            <template v-if="item.用途">｜{{ item.用途 }}</template>
          </li>
        </ul>
        <p v-else class="empty-state">暂无签认证据</p>
        <h4>需要重新验收的项</h4>
        <ul v-if="reviewTarget.需要重新验收的项.length">
          <li v-for="item in reviewTarget.需要重新验收的项" :key="item.验收id">
            验收 #{{ item.验收id }}（{{ item.登记编号 || '未编号' }}）{{ item.工序名称 }} — 当前 {{ item.当前状态 }}
          </li>
        </ul>
        <p v-else class="empty-state">暂无待重验项</p>
        <h4>待补材料</h4>
        <p v-if="!reviewTarget.待补材料.length" class="empty-state">暂无待补材料</p>
        <ul v-else>
          <li v-for="(item, index) in reviewTarget.待补材料" :key="index">{{ item }}</li>
        </ul>
        <div class="page-actions">
          <button class="btn primary" type="button" data-testid="close-review" @click="reviewTarget = null">
            关闭核对
          </button>
        </div>
      </div>
    </div>

    <div v-if="recheckTarget" class="modal-backdrop" data-testid="recheck-modal" @click.self="recheckTarget = null">
      <form class="modal" @submit.prevent="handleRecheck">
        <h3>复验确认（整改 #{{ recheckTarget.id }}）</h3>
        <p class="page-desc">旧签认仅作历史证据，需填写重验通过的新验收 id 后才能办结。</p>
        <label class="create-field">
          <span>新验收id</span>
          <input v-model.number="recheckInspectionId" data-testid="recheck-inspection" required />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="recheckTarget = null">取消</button>
          <button class="btn primary" data-testid="submit-recheck" type="submit" :disabled="submitting">
            {{ submitting ? '提交中…' : '凭新依据确认' }}
          </button>
        </div>
      </form>
    </div>
  </section>
</template>

<script setup lang="ts">
import { ref } from 'vue'

import {
  confirmAfterReinspection,
  fetchReviewPackage,
  submitSiteSignoff,
} from '@/api/backend-service'
import type { EntryRow, ReviewPackage, SiteSignoff } from '@/data/types'

const props = defineProps<{ rows: EntryRow[] }>()
const emit = defineEmits<{ (event: 'changed'): void }>()

const errorMessage = ref('')
const infoMessage = ref('')
const submitting = ref(false)

const signoffTarget = ref<EntryRow | null>(null)
const signoffForm = ref<Record<string, string | number>>({
  签认编号: '',
  依据验收id: '',
  签认日期: '',
  监理签认人: '',
  现场说明: '',
})
const reviewTarget = ref<ReviewPackage | null>(null)
const recheckTarget = ref<EntryRow | null>(null)
const recheckInspectionId = ref<number | null>(null)

function signoffCount(row: EntryRow): number {
  const evidence = row['现场签认']
  return Array.isArray(evidence) ? (evidence as SiteSignoff[]).length : 0
}

function flash(message: string, ok: boolean) {
  errorMessage.value = ok ? '' : message
  infoMessage.value = ok ? message : ''
}

function openSignoff(row: EntryRow) {
  errorMessage.value = ''
  infoMessage.value = ''
  signoffTarget.value = row
  signoffForm.value = { 签认编号: '', 依据验收id: '', 签认日期: '', 监理签认人: '', 现场说明: '' }
}

async function handleSignoff() {
  if (!signoffTarget.value) return
  submitting.value = true
  try {
    const result = await submitSiteSignoff(Number(signoffTarget.value.id), signoffForm.value)
    if (!result.ok) {
      flash(result.message, false)
      return
    }
    flash(result.message, true)
    signoffTarget.value = null
    emit('changed')
  } catch (error) {
    flash(error instanceof Error ? error.message : '现场签认提交失败', false)
  } finally {
    submitting.value = false
  }
}

async function openReview(row: EntryRow) {
  errorMessage.value = ''
  infoMessage.value = ''
  try {
    const result = await fetchReviewPackage(Number(row.id))
    reviewTarget.value = result.package
  } catch (error) {
    flash(error instanceof Error ? error.message : '核对清单读取失败', false)
  }
}

function openRecheck(row: EntryRow) {
  errorMessage.value = ''
  infoMessage.value = ''
  recheckTarget.value = row
  recheckInspectionId.value = null
}

async function handleRecheck() {
  if (!recheckTarget.value || recheckInspectionId.value == null) return
  submitting.value = true
  try {
    const result = await confirmAfterReinspection(
      Number(recheckTarget.value.id),
      recheckInspectionId.value,
    )
    if (!result.ok) {
      flash(result.message, false)
      return
    }
    flash(result.message, true)
    recheckTarget.value = null
    emit('changed')
  } catch (error) {
    flash(error instanceof Error ? error.message : '复验确认失败', false)
  } finally {
    submitting.value = false
  }
}
</script>
