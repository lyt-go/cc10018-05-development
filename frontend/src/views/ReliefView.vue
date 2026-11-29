<template>
  <section class="page relief-page" data-module="red_tide_relief">
    <header class="page-head">
      <div>
        <h2>赤潮解除核验</h2>
        <p class="page-desc">
          同一海域两个不同日期的低藻密度合格观测方可办理解除；重复采样只计一次。
          复采安排自动关联调查航次，未受理的解除不撤销已确认出航的复采。
        </p>
      </div>
      <div class="page-actions">
        <button
          class="btn"
          type="button"
          :class="{ primary: tab === 'voyage' }"
          data-testid="tab-voyage"
          @click="switchTab('voyage')"
        >
          航次确认页
        </button>
        <button
          class="btn"
          type="button"
          :class="{ primary: tab === 'relief' }"
          data-testid="tab-relief"
          @click="switchTab('relief')"
        >
          解除核验台
        </button>
      </div>
    </header>

    <p v-if="message" class="info-banner" :class="errorMessage ? 'error-banner' : 'ok-banner'" data-testid="relief-message">
      {{ errorMessage || message }}
    </p>

    <!-- ===================== 解除核验台 ===================== -->
    <div v-if="tab === 'relief'" class="relief-layout">
      <aside class="case-list">
        <h3>赤潮记录</h3>
        <ul>
          <li
            v-for="row in redTideRows"
            :key="String(row.id)"
            class="case-item"
            :class="{ active: selectedId === Number(row.id) }"
            :data-testid="`case-${row.id}`"
            @click="selectCase(Number(row.id))"
          >
            <strong>#{{ row.id }} {{ row.发生海域 }} · {{ row.优势藻种 }}</strong>
            <span class="case-status" :data-status="String(row.status)">{{ row.status }}</span>
          </li>
        </ul>
      </aside>

      <div v-if="caseData" class="case-detail" :data-testid="`case-detail-${selectedId}`">
        <h3>
          赤潮记录 #{{ caseData.赤潮记录.id }}（{{ caseData.赤潮记录.发生海域 }}）
          <span class="case-status">{{ caseData.赤潮记录.status }}</span>
        </h3>

        <div class="stat-row">
          <article class="stat-card">
            <span class="stat-label">合格观测日期数</span>
            <strong class="stat-value" data-testid="qualified-date-count">{{ caseData.合格观测日期.length }}</strong>
          </article>
          <article class="stat-card">
            <span class="stat-label">合格观测日期</span>
            <strong class="stat-value">{{ caseData.合格观测日期.join('、') || '—' }}</strong>
          </article>
          <article class="stat-card">
            <span class="stat-label">生效回执</span>
            <strong class="stat-value" data-testid="active-receipt">{{ caseData.生效回执编号 ?? '无' }}</strong>
          </article>
        </div>

        <!-- 观测录入 -->
        <div class="panel">
          <h4>录入复采观测</h4>
          <form class="inline-form" @submit.prevent="onAddObservation">
            <label><span>观测日期</span>
              <input v-model="obsForm.观测日期" data-testid="obs-date" type="date" required />
            </label>
            <label><span>藻密度（个/升）</span>
              <input v-model="obsForm.藻密度" data-testid="obs-density" inputmode="decimal" required />
            </label>
            <label><span>观测海域（留空取发生海域）</span>
              <input v-model="obsForm.观测海域" data-testid="obs-area" :placeholder="caseData.赤潮记录.发生海域" />
            </label>
            <label><span>观测人</span>
              <input v-model="obsForm.观测人" data-testid="obs-observer" />
            </label>
            <button class="btn primary" data-testid="submit-observation" type="submit">提交观测</button>
          </form>
        </div>

        <!-- 观测列表 -->
        <div class="panel">
          <h4>观测明细（同日期重复采样只计一次）</h4>
          <table class="data-table">
            <thead>
              <tr><th>id</th><th>观测日期</th><th>海域</th><th>藻密度</th><th>判定</th><th>状态</th><th>迟到更正</th></tr>
            </thead>
            <tbody>
              <tr v-for="obs in caseData.观测列表" :key="obs.id" :data-testid="`obs-row-${obs.id}`">
                <td>{{ obs.id }}</td>
                <td>{{ obs.观测日期 }}</td>
                <td>{{ obs.观测海域 }}</td>
                <td>{{ obs.藻密度 }}</td>
                <td>{{ obs.合格 ? '合格' : '高值不合格' }}</td>
                <td>{{ obs.已更正 ? '已被更正' : '有效' }}</td>
                <td>
                  <button
                    v-if="!obs.已更正"
                    class="link"
                    type="button"
                    :data-testid="`correct-obs-${obs.id}`"
                    @click="openCorrection(obs)"
                  >
                    迟到报告更正
                  </button>
                  <span v-else>更正自 #{{ obs.更正自 ?? '—' }}</span>
                </td>
              </tr>
              <tr v-if="!caseData.观测列表.length">
                <td colspan="7" class="empty-state">暂无观测</td>
              </tr>
            </tbody>
          </table>
        </div>

        <!-- 迟到报告更正 -->
        <div v-if="correctingObs" class="panel" data-testid="correction-panel">
          <h4>迟到报告更正：观测 #{{ correctingObs.id }}（{{ correctingObs.观测日期 }}）</h4>
          <form class="inline-form" @submit.prevent="onCorrectObservation">
            <label><span>更正后藻密度</span>
              <input v-model="correctionForm.新藻密度" data-testid="correction-density" inputmode="decimal" required />
            </label>
            <label><span>更正说明</span>
              <input v-model="correctionForm.更正说明" data-testid="correction-note" placeholder="现场迟到报告" />
            </label>
            <button class="btn primary" data-testid="submit-correction" type="submit">提交更正</button>
            <button class="btn ghost" type="button" @click="correctingObs = null">取消</button>
          </form>
          <p class="hint">更正只追加新观测记录，已生效回执保持原样，不会被无声改动。</p>
        </div>

        <!-- 复采安排 -->
        <div class="panel">
          <h4>提交复采安排（解除核验请求）</h4>
          <form class="inline-form" @submit.prevent="onSubmitRequest">
            <label><span>计划复采日期</span>
              <input v-model="requestForm.计划复采日期" data-testid="plan-date" type="date" />
            </label>
            <label><span>提交人</span>
              <input v-model="requestForm.提交人" data-testid="plan-submitter" />
            </label>
            <label><span>备注</span>
              <input v-model="requestForm.备注" data-testid="plan-remark" />
            </label>
            <button class="btn primary" data-testid="submit-relief-request" type="submit">提交解除核验</button>
          </form>
          <p v-if="caseData.复采安排" class="hint" :data-testid="`plan-${caseData.复采安排.请求编号}`">
            已关联航次 {{ caseData.复采安排.航次编号 }}（状态：{{ caseData.复采安排.状态 }}）
            <template v-if="caseData.复采安排.处置结果">；处置：{{ caseData.复采安排.处置结果 }}</template>
          </p>
        </div>

        <!-- 核验请求与受理 -->
        <div class="panel">
          <h4>核验请求与受理</h4>
          <table class="data-table">
            <thead>
              <tr><th>请求编号</th><th>状态</th><th>关联航次</th><th>提交时间</th><th>受理操作</th></tr>
            </thead>
            <tbody>
              <tr v-for="req in caseData.核验请求" :key="req.请求编号" :data-testid="`req-row-${req.请求编号}`">
                <td>{{ req.请求编号 }}</td>
                <td>{{ req.状态 }}</td>
                <td>{{ req.关联航次编号 }}</td>
                <td>{{ req.提交时间 }}</td>
                <td>
                  <template v-if="req.状态 === '待核验'">
                    <button class="link" type="button" :data-testid="`review-accept-${req.请求编号}`" @click="onReview(req, '受理')">
                      受理解除
                    </button>
                    <button class="link danger" type="button" :data-testid="`review-reject-${req.请求编号}`" @click="onReview(req, '不予受理')">
                      不予受理
                    </button>
                  </template>
                  <span v-else>已办结 · 回执 {{ req.回执编号 }}</span>
                </td>
              </tr>
              <tr v-if="!caseData.核验请求.length">
                <td colspan="5" class="empty-state">暂无核验请求</td>
              </tr>
            </tbody>
          </table>
        </div>

        <!-- 回执 -->
        <div class="panel">
          <h4>处理回执（不可变）</h4>
          <table class="data-table">
            <thead>
              <tr><th>回执编号</th><th>结果</th><th>依据观测日期</th><th>核验人</th><th>核验时间</th><th>是否生效</th></tr>
            </thead>
            <tbody>
              <tr v-for="receipt in caseData.回执列表" :key="receipt.回执编号" :data-testid="`receipt-row-${receipt.回执编号}`">
                <td>{{ receipt.回执编号 }}</td>
                <td>{{ receipt.结果 }}</td>
                <td>{{ receipt.合格观测日期.join('、') }}（{{ receipt.合格观测日期数 }} 个）</td>
                <td>{{ receipt.核验人 }}</td>
                <td>{{ receipt.核验时间 }}</td>
                <td>{{ receipt.回执编号 === caseData.生效回执编号 ? '生效中' : '历史' }}</td>
              </tr>
              <tr v-if="!caseData.回执列表.length">
                <td colspan="6" class="empty-state">暂无回执</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
      <div v-else class="case-empty">请从左侧选择一条赤潮记录</div>
    </div>

    <!-- ===================== 航次确认页 ===================== -->
    <div v-else class="voyage-panel">
      <div class="panel">
        <h4>航次确认页</h4>
        <form class="inline-form" @submit.prevent="onLoadVoyage">
          <label><span>航次 id</span>
            <input v-model.number="voyageIdInput" data-testid="voyage-id-input" type="number" min="1" required />
          </label>
          <button class="btn primary" data-testid="load-voyage" type="submit">打开任务详情</button>
          <button class="btn" type="button" data-testid="confirm-depart" @click="onConfirmDepart">确认出航</button>
        </form>
        <p class="hint">复采航次也可在「调查航次」列表直接领取；未受理的解除不会撤销已确认的复采与安全任务。</p>
      </div>

      <div v-if="voyageData" :data-testid="`voyage-detail-${voyageData.航次id}`">
        <h3>
          {{ voyageData.航次编号 }} · {{ voyageData.调查海域 }}
          <span class="case-status">{{ voyageData.航次状态 }}</span>
        </h3>
        <div class="panel">
          <h4>安全任务（受理后仍保留）</h4>
          <ul>
            <li v-for="task in voyageData.安全任务" :key="task.类型 + task.确认时间">
              {{ task.类型 }}：{{ task.内容 }}（{{ task.确认时间 }}）
            </li>
            <li v-if="!voyageData.安全任务.length" class="empty-state">暂无安全任务，确认出航后自动预置</li>
          </ul>
        </div>
        <div class="panel">
          <h4>复采任务核对</h4>
          <table class="data-table">
            <thead>
              <tr>
                <th>赤潮记录</th><th>海域</th><th>请求</th><th>合格日期</th><th>材料就绪</th>
                <th>复采判定</th><th>处置提示</th><th>生效回执</th><th>处置结果</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="task in voyageData.复采任务" :key="task.请求编号" :data-testid="`voyage-task-${task.赤潮记录}`">
                <td>#{{ task.赤潮记录 }}</td>
                <td>{{ task.发生海域 }}</td>
                <td>{{ task.请求编号 }}（{{ task.请求状态 }}）</td>
                <td>{{ task.合格观测日期.join('、') || '—' }}（{{ task.合格观测日期数 }} 个）</td>
                <td :data-testid="`ready-${task.赤潮记录}`">{{ task.核验就绪 ? '可办理解除' : '需等待确认' }}</td>
                <td :data-testid="`decision-${task.赤潮记录}`">{{ task.复采判定 }}</td>
                <td>{{ task.处置提示 }}</td>
                <td>{{ task.生效回执 ? `${task.生效回执.回执编号}（${task.生效回执.结果}）` : '无' }}</td>
                <td>{{ task.处置结果 ?? '—' }}</td>
              </tr>
              <tr v-if="!voyageData.复采任务.length">
                <td colspan="9" class="empty-state">该航次暂无关联复采项</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'

import { listEntries, runAction } from '@/api/backend-service'
import {
  addObservation,
  correctObservation,
  getReliefCase,
  getVoyageConfirmation,
  reviewReliefRequest,
  submitReliefRequest,
  type Observation,
  type ReliefCase,
  type ReliefRequest,
  type VoyageConfirmation,
} from '@/api/relief-service'
import type { EntryRow } from '@/data/types'

const tab = ref<'relief' | 'voyage'>('relief')
const redTideRows = ref<EntryRow[]>([])
const selectedId = ref<number | null>(null)
const caseData = ref<ReliefCase | null>(null)
const message = ref('')
const errorMessage = ref('')

const obsForm = ref({ 观测日期: '', 藻密度: '', 观测海域: '', 观测人: '' })
const requestForm = ref({ 计划复采日期: '', 提交人: '', 备注: '' })
const correctingObs = ref<Observation | null>(null)
const correctionForm = ref({ 新藻密度: '', 更正说明: '' })

const voyageIdInput = ref<number | null>(null)
const voyageData = ref<VoyageConfirmation | null>(null)

function flash(text: string, isError = false) {
  message.value = isError ? '' : text
  errorMessage.value = isError ? text : ''
}

async function loadRedTideList() {
  const payload = await listEntries('red_tide_alert', {})
  redTideRows.value = payload.items
}

async function selectCase(id: number) {
  selectedId.value = id
  await refreshCase()
}

async function refreshCase() {
  if (selectedId.value === null) return
  caseData.value = await getReliefCase(selectedId.value)
}

async function onAddObservation() {
  if (selectedId.value === null) return
  try {
    const result = await addObservation(selectedId.value, {
      观测日期: obsForm.value.观测日期,
      藻密度: obsForm.value.藻密度,
      观测海域: obsForm.value.观测海域 || undefined,
      观测人: obsForm.value.观测人 || undefined,
    })
    obsForm.value = { 观测日期: '', 藻密度: '', 观测海域: '', 观测人: '' }
    flash(result.message)
    await Promise.all([refreshCase(), loadRedTideList()])
  } catch (error) {
    flash(error instanceof Error ? error.message : '观测录入失败', true)
  }
}

function openCorrection(obs: Observation) {
  correctingObs.value = obs
  correctionForm.value = { 新藻密度: '', 更正说明: '' }
}

async function onCorrectObservation() {
  if (selectedId.value === null || correctingObs.value === null) return
  try {
    const result = await correctObservation(selectedId.value, correctingObs.value.id, {
      新藻密度: correctionForm.value.新藻密度,
      更正说明: correctionForm.value.更正说明 || undefined,
    })
    correctingObs.value = null
    flash(result.message)
    await refreshCase()
  } catch (error) {
    flash(error instanceof Error ? error.message : '观测更正失败', true)
  }
}

async function onSubmitRequest() {
  if (selectedId.value === null) return
  try {
    const result = await submitReliefRequest(selectedId.value, {
      计划复采日期: requestForm.value.计划复采日期 || undefined,
      提交人: requestForm.value.提交人 || undefined,
      备注: requestForm.value.备注 || undefined,
    })
    requestForm.value = { 计划复采日期: '', 提交人: '', 备注: '' }
    flash(result.message)
    await refreshCase()
  } catch (error) {
    flash(error instanceof Error ? error.message : '复采安排提交失败', true)
  }
}

async function onReview(req: ReliefRequest, decision: string) {
  try {
    const result = await reviewReliefRequest(req.请求编号, { 结论: decision })
    flash(result.message)
    await Promise.all([refreshCase(), loadRedTideList()])
  } catch (error) {
    flash(error instanceof Error ? error.message : '受理失败', true)
  }
}

async function onLoadVoyage() {
  if (voyageIdInput.value === null) return
  try {
    voyageData.value = await getVoyageConfirmation(voyageIdInput.value)
    flash(`已打开航次 ${voyageData.value.航次编号} 的任务详情`)
  } catch (error) {
    voyageData.value = null
    flash(error instanceof Error ? error.message : '航次读取失败', true)
  }
}

async function onConfirmDepart() {
  if (voyageIdInput.value === null) {
    flash('请先填写航次 id', true)
    return
  }
  try {
    const result = await runAction('research_voyage', voyageIdInput.value, '确认出航')
    if (!result.ok) throw new Error(result.message)
    flash(result.message ?? '已确认出航')
    await onLoadVoyage()
  } catch (error) {
    flash(error instanceof Error ? error.message : '确认出航失败', true)
  }
}

function switchTab(next: 'relief' | 'voyage') {
  tab.value = next
}

onMounted(async () => {
  try {
    await loadRedTideList()
    if (redTideRows.value.length) {
      await selectCase(Number(redTideRows.value[0].id))
    }
  } catch (error) {
    flash(error instanceof Error ? error.message : '赤潮记录读取失败', true)
  }
})
</script>

<style scoped>
.relief-page .page-actions { gap: 0.5rem; }
.relief-layout { display: grid; grid-template-columns: 280px 1fr; gap: 1rem; align-items: start; }
.case-list { background: var(--bg-card, #fff); border: 1px solid var(--border, #e0e0e0); border-radius: 6px; padding: 0.75rem; }
.case-list h3 { margin: 0 0 0.5rem; }
.case-list ul { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 0.4rem; }
.case-item { padding: 0.5rem; border-radius: 4px; cursor: pointer; display: flex; justify-content: space-between; gap: 0.5rem; align-items: center; }
.case-item:hover { background: var(--bg-hover, #f3f6fa); }
.case-item.active { background: #e8f0fe; }
.case-status { font-size: 0.8rem; color: var(--text-secondary, #666); border: 1px solid var(--border, #ddd); padding: 0 0.4rem; border-radius: 10px; white-space: nowrap; }
.case-detail { display: flex; flex-direction: column; gap: 1rem; }
.case-empty { padding: 2rem; color: var(--text-secondary, #666); background: var(--bg-card, #fff); border-radius: 6px; }
.panel { background: var(--bg-card, #fff); border: 1px solid var(--border, #e0e0e0); border-radius: 6px; padding: 0.9rem; }
.panel h4 { margin: 0 0 0.6rem; }
.inline-form { display: flex; flex-wrap: wrap; gap: 0.6rem; align-items: flex-end; }
.inline-form label { display: flex; flex-direction: column; font-size: 0.85rem; gap: 0.2rem; }
.inline-form input { min-width: 150px; }
.hint { color: var(--text-secondary, #666); font-size: 0.85rem; margin: 0.5rem 0 0; }
.info-banner { padding: 0.6rem 0.9rem; border-radius: 6px; margin: 0.5rem 0; }
.ok-banner { background: #e8f5e9; color: #2e7d32; }
.error-banner { background: #fde8e8; color: #c0392b; }
.link.danger { color: #c0392b; }
.voyage-panel { display: flex; flex-direction: column; gap: 1rem; }
</style>
