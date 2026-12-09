<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { scenesApi, type Scene, type SceneSegment, type SceneType } from '../api/scenes'
import { projectsApi } from '../api/projects'
import { useProjectStore } from '../stores/project'

const route = useRoute()
const store = useProjectStore()
const projectId = computed(() => route.params.id as string)

const TYPES: { type: SceneType; label: string }[] = [
  { type: 'slide', label: '配图 + 运镜' },
  { type: 'title', label: '标题卡' },
  { type: 'compare', label: '左右大数字对比' },
  { type: 'bars', label: '柱状图' },
  { type: 'stat', label: '关键数字(圆环)' },
  { type: 'bullets', label: '要点逐条出现' },
  { type: 'diagram', label: 'AI 插画图解(插画 + 动态标注)' },
]
const MARK_KINDS = [
  { value: 'point', label: '圈出并标注' },
  { value: 'arrow', label: '箭头(从 A 指向 B)' },
  { value: 'flow', label: '粒子流动(从 A 流向 B)' },
  { value: 'zoom', label: '镜头推近' },
]
const MOTIONS = [
  { value: 'zoom-in', label: '缓慢推近' },
  { value: 'zoom-out', label: '缓慢拉远' },
  { value: 'pan-left', label: '向左平移' },
  { value: 'pan-right', label: '向右平移' },
]

// 切换模板时给一份可直接改的初始内容
function blank(type: SceneType, text: string): Scene {
  const first = (text.split(/[。！？]/)[0] ?? '').slice(0, 16)
  switch (type) {
    case 'slide': return { type, motion: 'zoom-in' }
    case 'title': return { type, kicker: '', title: first, subtitle: '' }
    case 'compare': return {
      type, kicker: '', heading: first, cue: '', footnote: '',
      left: { label: '', value: 0, decimals: 0, unit: '', color: '#2BAE66' },
      right: { label: '', value: 0, decimals: 0, unit: '', color: '#C8412E' },
    }
    case 'bars': return { type, kicker: '', heading: first, unit: '', decimals: 0, items: [{ label: '', value: 0, cue: '' }, { label: '', value: 0, cue: '' }] }
    case 'stat': return { type, kicker: '', heading: first, value: 0, decimals: 0, suffix: '%', caption: '' }
    case 'bullets': return { type, kicker: '', heading: first, items: [{ text: '', cue: '' }] }
    case 'diagram': return { type, kicker: '', heading: first, art_prompt: '', marks: [{ kind: 'point', target: '', text: '', cue: '' }] }
  }
}

type Row = SceneSegment & { draft: Scene; dirty: boolean; previewUrl: string | null; previewing: boolean; saving: boolean; drawing: boolean }
const rows = ref<Row[]>([])
const engine = ref('slideshow')
const loading = ref(false)
const planning = ref(false)

async function load() {
  loading.value = true
  try {
    const { data } = await scenesApi.list(projectId.value)
    engine.value = data.engine
    rows.value = data.segments.map((s) => reactive({
      ...s,
      draft: s.scene ? JSON.parse(JSON.stringify(s.scene)) : blank('slide', s.text),
      dirty: false,
      previewUrl: null,
      previewing: false,
      saving: false,
      drawing: false,
    })) as Row[]
  } finally {
    loading.value = false
  }
}

async function setEngine(v: string) {
  try {
    await projectsApi.update(projectId.value, { video_template: v })
    engine.value = v
    if (store.currentProject) (store.currentProject as any).video_template = v
    ElMessage.success(v === 'remotion' ? '已切换到动画引擎,重新执行"视频合成"即可出片' : '已切换回传统幻灯片')
  } catch {
    ElMessage.error('切换失败')
  }
}

function changeType(row: Row, t: SceneType) {
  row.draft = blank(t, row.text)
  row.dirty = true
}

function touch(row: Row) { row.dirty = true }

// slide 且没改运镜时存成空,让后端按段落序号自动轮换运镜
function toSave(row: Row): Scene | null {
  return row.draft.type === 'slide' && !row.dirty && !row.scene ? null : row.draft
}

async function save(row: Row) {
  row.saving = true
  try {
    await scenesApi.save(projectId.value, row.id, toSave(row))
    row.scene = toSave(row)
    row.dirty = false
    if (row.draft.type === 'diagram') {
      // 没有插画就生成;已有插画就按新的标注重新定位
      await drawArt(row, !row.draft.art)
      return
    }
    await preview(row)
  } catch (e: any) {
    ElMessage.error(e?.response?.data?.detail || '保存失败')
  } finally {
    row.saving = false
  }
}

async function drawArt(row: Row, regenerate: boolean) {
  if (row.dirty) {
    await scenesApi.save(projectId.value, row.id, row.draft)
    row.dirty = false
  }
  row.drawing = true
  const before = ((row.draft.marks as any[]) || []).length
  try {
    const { data } = await scenesApi.art(projectId.value, row.id, regenerate)
    row.scene = data.scene
    row.draft = JSON.parse(JSON.stringify(data.scene))
    if (((row.draft.marks as any[]) || []).length < before) ElMessage.warning('有的标注在图里没找到位置,已去掉')
    await preview(row)
  } catch (e: any) {
    ElMessage.error(e?.response?.data?.detail || '插画生成失败')
  } finally {
    row.drawing = false
  }
}

async function illustrate(row: Row) {
  row.drawing = true
  try {
    const { data } = await scenesApi.illustrate(projectId.value, row.id)
    row.scene = data.scene
    row.draft = JSON.parse(JSON.stringify(data.scene))
    row.dirty = false
    await preview(row)
  } catch (e: any) {
    ElMessage.error(e?.response?.data?.detail || 'AI 插画失败')
  } finally {
    row.drawing = false
  }
}

async function resetToImage(row: Row) {
  row.draft = blank('slide', row.text)
  await scenesApi.save(projectId.value, row.id, null)
  row.scene = null
  row.dirty = false
  row.previewUrl = null
}

async function preview(row: Row) {
  row.previewing = true
  try {
    const { data } = await scenesApi.preview(projectId.value, row.id)
    row.previewUrl = data.url
  } catch (e: any) {
    ElMessage.error(e?.response?.data?.detail || '预览失败')
  } finally {
    row.previewing = false
  }
}

async function plan() {
  const hasAny = rows.value.some((r) => r.scene)
  let overwrite = false
  if (hasAny) {
    try {
      await ElMessageBox.confirm('已经有段落设置了分镜。要让 AI 全部重新规划吗?选"只补空白"会保留你已经改过的段落。',
        'AI 规划分镜', { confirmButtonText: '全部重新规划', cancelButtonText: '只补空白', distinguishCancelAndClose: true })
      overwrite = true
    } catch (action) {
      if (action !== 'cancel') return
    }
  }
  planning.value = true
  try {
    const { data } = await scenesApi.plan(projectId.value, overwrite)
    ElMessage.success(`完成:${data.changed} 段已规划,其中 ${data.animated} 段使用动画模板`)
    await load()
  } catch (e: any) {
    ElMessage.error(e?.response?.data?.detail || 'AI 规划失败')
  } finally {
    planning.value = false
  }
}

async function previewAll() {
  for (const r of rows.value) await preview(r)
}

const typeLabel = (t: string) => TYPES.find((x) => x.type === t)?.label || t
const fmtDur = (d: number | null) => (d ? `${d.toFixed(1)} 秒` : '')

onMounted(load)
</script>

<template>
  <div v-loading="loading">
    <el-card shadow="never" style="margin-bottom: 16px;">
      <div style="display: flex; align-items: center; gap: 16px; flex-wrap: wrap;">
        <div>
          <span style="font-weight: bold; margin-right: 8px;">成片引擎</span>
          <el-radio-group :model-value="engine" @change="(v: any) => setEngine(v)">
            <el-radio-button value="slideshow">传统幻灯片</el-radio-button>
            <el-radio-button value="remotion">动画引擎</el-radio-button>
          </el-radio-group>
        </div>
        <div style="flex: 1;" />
        <el-button @click="previewAll" :disabled="!rows.length">全部预览</el-button>
        <el-button type="primary" :loading="planning" @click="plan">AI 规划分镜</el-button>
      </div>
      <div style="margin-top: 10px; color: #909399; font-size: 13px;">
        分镜只在"动画引擎"下生效。AI 会按口播稿给每段挑模板、填数字和要点,数字必须出自口播原文;你可以逐段修改。
        "出场时机"填口播里的几个字,念到那里时元素才出现。
      </div>
    </el-card>

    <el-empty v-if="!loading && !rows.length" description="还没有段落,请先完成前面的步骤" />

    <el-card v-for="row in rows" :key="row.id" shadow="never" style="margin-bottom: 12px;">
      <div style="display: flex; gap: 16px;">
        <!-- 左:预览 -->
        <div style="width: 384px; flex-shrink: 0;">
          <div style="width: 384px; height: 216px; background: #f2f3f5; border-radius: 6px; overflow: hidden; position: relative;"
               v-loading="row.previewing || row.drawing" :element-loading-text="row.drawing ? '正在画插画…' : ''">
            <img v-if="row.previewUrl" :src="row.previewUrl" style="width: 100%; height: 100%; object-fit: cover;" />
            <img v-else-if="row.draft.type === 'diagram' && row.draft.art" :src="`/data/${row.draft.art}`"
                 style="width: 100%; height: 100%; object-fit: cover; opacity: 0.85;" />
            <img v-else-if="row.draft.type === 'slide' && row.image_url" :src="row.image_url"
                 style="width: 100%; height: 100%; object-fit: contain; opacity: 0.85;" />
            <div v-else style="height: 100%; display: flex; align-items: center; justify-content: center; color: #909399;">
              点"预览"查看画面
            </div>
          </div>
          <div style="margin-top: 8px; display: flex; gap: 8px; align-items: center;">
            <el-tag size="small">段落 {{ row.order + 1 }}</el-tag>
            <span style="color: #909399; font-size: 12px;">{{ fmtDur(row.duration) }}</span>
            <div style="flex: 1;" />
            <el-button size="small" @click="preview(row)" :loading="row.previewing">预览</el-button>
          </div>
        </div>

        <!-- 右:口播 + 模板表单 -->
        <div style="flex: 1; min-width: 0;">
          <div style="font-size: 13px; color: #606266; line-height: 1.6; margin-bottom: 10px; max-height: 64px; overflow: auto;">
            {{ row.text }}
          </div>
          <div style="display: flex; gap: 8px; align-items: center; margin-bottom: 10px;">
            <el-select :model-value="row.draft.type" @change="(t: any) => changeType(row, t)" style="width: 180px;" size="small">
              <el-option v-for="t in TYPES" :key="t.type" :label="t.label" :value="t.type" />
            </el-select>
            <el-tag v-if="row.scene && row.scene.type !== 'slide'" type="success" size="small">动画</el-tag>
            <el-tag v-if="row.dirty" type="warning" size="small">未保存</el-tag>
            <div style="flex: 1;" />
            <el-button size="small" text type="primary" :loading="row.drawing" @click="illustrate(row)"
                       v-if="row.draft.type !== 'diagram'">改成 AI 插画</el-button>
            <el-button size="small" text @click="resetToImage(row)" v-if="row.scene">恢复配图</el-button>
            <el-button size="small" type="primary" :disabled="!row.dirty" :loading="row.saving" @click="save(row)">保存并预览</el-button>
          </div>

          <el-form size="small" label-width="72px" @input="touch(row)" @change="touch(row)">
            <template v-if="row.draft.type === 'slide'">
              <el-form-item label="运镜">
                <el-select v-model="row.draft.motion" style="width: 160px;" @change="touch(row)">
                  <el-option v-for="m in MOTIONS" :key="m.value" :label="m.label" :value="m.value" />
                </el-select>
                <span v-if="!row.image_url" style="margin-left: 8px; color: #e6a23c;">这一段还没有配图</span>
              </el-form-item>
            </template>

            <template v-else>
              <el-form-item label="小标">
                <el-input v-model="row.draft.kicker" style="width: 200px;" placeholder="可选,很短" />
              </el-form-item>
            </template>

            <template v-if="row.draft.type === 'title'">
              <el-form-item label="大标题"><el-input v-model="row.draft.title" /></el-form-item>
              <el-form-item label="副标题"><el-input v-model="row.draft.subtitle" placeholder="可选" /></el-form-item>
            </template>

            <template v-if="['compare', 'bars', 'stat', 'bullets', 'diagram'].includes(row.draft.type)">
              <el-form-item label="标题"><el-input v-model="row.draft.heading" /></el-form-item>
            </template>

            <template v-if="row.draft.type === 'compare'">
              <el-form-item v-for="side in ['left', 'right']" :key="side" :label="side === 'left' ? '左边' : '右边'">
                <div style="display: flex; gap: 6px; flex-wrap: wrap;">
                  <el-input v-model="row.draft[side].label" placeholder="名称" style="width: 130px;" />
                  <el-input-number v-model="row.draft[side].value" :controls="false" style="width: 90px;" @change="touch(row)" />
                  <el-input v-model="row.draft[side].unit" placeholder="单位" style="width: 80px;" />
                  <el-input-number v-model="row.draft[side].decimals" :min="0" :max="3" style="width: 90px;" @change="touch(row)" />
                  <el-color-picker v-model="row.draft[side].color" @change="touch(row)" />
                </div>
              </el-form-item>
              <el-form-item label="出场时机"><el-input v-model="row.draft.cue" placeholder="右边在口播念到这几个字时出现" /></el-form-item>
              <el-form-item label="补充"><el-input v-model="row.draft.footnote" placeholder="可选" /></el-form-item>
            </template>

            <template v-if="row.draft.type === 'bars'">
              <el-form-item label="单位">
                <el-input v-model="row.draft.unit" style="width: 100px;" />
                <span style="margin: 0 6px 0 16px;">小数位</span>
                <el-input-number v-model="row.draft.decimals" :min="0" :max="3" style="width: 90px;" @change="touch(row)" />
                <span style="margin: 0 6px 0 16px;">强调第</span>
                <el-select v-model="row.draft.highlight" clearable style="width: 90px;" @change="touch(row)">
                  <el-option v-for="(_, i) in (row.draft.items as any[])" :key="i" :label="`${i + 1}`" :value="i" />
                </el-select>
                <span style="margin-left: 6px;">根</span>
              </el-form-item>
              <el-form-item v-for="(it, i) in (row.draft.items as any[])" :key="i" :label="`柱 ${i + 1}`">
                <div style="display: flex; gap: 6px;">
                  <el-input v-model="it.label" placeholder="名称" style="width: 130px;" />
                  <el-input-number v-model="it.value" :controls="false" style="width: 90px;" @change="touch(row)" />
                  <el-input v-model="it.cue" placeholder="出场时机" style="width: 160px;" />
                  <el-button text type="danger" @click="row.draft.items.splice(i, 1); touch(row)">删除</el-button>
                </div>
              </el-form-item>
              <el-form-item><el-button text type="primary" @click="row.draft.items.push({ label: '', value: 0, cue: '' }); touch(row)">+ 加一根柱子</el-button></el-form-item>
            </template>

            <template v-if="row.draft.type === 'stat'">
              <el-form-item label="数字">
                <div style="display: flex; gap: 6px; align-items: center;">
                  <el-input-number v-model="row.draft.value" :controls="false" style="width: 90px;" @change="touch(row)" />
                  <el-input v-model="row.draft.suffix" placeholder="% 或单位" style="width: 90px;" />
                  <el-input v-model="row.draft.caption" placeholder="这个数字的含义" style="width: 220px;" />
                </div>
              </el-form-item>
              <el-form-item label="对照数字">
                <el-switch :model-value="!!row.draft.versus"
                           @change="(v: any) => { row.draft.versus = v ? { value: 0, suffix: row.draft.suffix, caption: '', cue: '' } : undefined; touch(row) }" />
              </el-form-item>
              <el-form-item v-if="row.draft.versus" label=" ">
                <div style="display: flex; gap: 6px;">
                  <el-input-number v-model="row.draft.versus.value" :controls="false" style="width: 90px;" @change="touch(row)" />
                  <el-input v-model="row.draft.versus.suffix" placeholder="单位" style="width: 80px;" />
                  <el-input v-model="row.draft.versus.caption" placeholder="含义" style="width: 180px;" />
                  <el-input v-model="row.draft.versus.cue" placeholder="出场时机" style="width: 140px;" />
                </div>
              </el-form-item>
            </template>

            <template v-if="row.draft.type === 'diagram'">
              <el-form-item label="插画描述">
                <el-input v-model="row.draft.art_prompt" type="textarea" :autosize="{ minRows: 2, maxRows: 5 }"
                          placeholder="画什么结构、什么视角、各部分的位置;不用写风格和文字" />
              </el-form-item>
              <el-form-item v-for="(m, i) in (row.draft.marks as any[])" :key="i" :label="`标注 ${i + 1}`">
                <div style="display: flex; gap: 6px; flex-wrap: wrap; width: 100%;">
                  <el-select v-model="m.kind" style="width: 170px;" @change="touch(row)">
                    <el-option v-for="k in MARK_KINDS" :key="k.value" :label="k.label" :value="k.value" />
                  </el-select>
                  <el-input v-if="m.kind === 'arrow' || m.kind === 'flow'" v-model="m.from_target" placeholder="起点结构" style="width: 120px;" />
                  <el-input v-model="m.target" :placeholder="m.kind === 'arrow' || m.kind === 'flow' ? '终点结构' : '图中的结构'" style="width: 120px;" />
                  <el-input v-if="m.kind !== 'zoom'" v-model="m.text" placeholder="标签文字" style="width: 120px;" />
                  <el-input v-model="m.cue" placeholder="出场时机" style="width: 130px;" />
                  <el-tag v-if="m.at" size="small" type="success">已定位</el-tag>
                  <el-tag v-else-if="row.draft.art" size="small" type="info">保存后定位</el-tag>
                  <el-button text type="danger" @click="row.draft.marks.splice(i, 1); touch(row)">删除</el-button>
                </div>
              </el-form-item>
              <el-form-item>
                <el-button text type="primary" @click="row.draft.marks.push({ kind: 'point', target: '', text: '', cue: '' }); touch(row)">+ 加一个标注</el-button>
                <div style="flex: 1;" />
                <el-button size="small" :loading="row.drawing" @click="drawArt(row, true)">
                  {{ row.draft.art ? '重画插画' : '生成插画' }}
                </el-button>
              </el-form-item>
              <div style="color: #909399; font-size: 12px; margin: -6px 0 8px 72px;">
                结构名要写成图里看得见的东西,如"垂体""生长板";保存时会自动在图上找到位置。重画插画约 20 秒、一毛多钱。
              </div>
            </template>

            <template v-if="row.draft.type === 'bullets'">
              <el-form-item v-for="(it, i) in (row.draft.items as any[])" :key="i" :label="`要点 ${i + 1}`">
                <div style="display: flex; gap: 6px; width: 100%;">
                  <el-input v-model="it.text" placeholder="要点(≤18 字)" />
                  <el-input v-model="it.cue" placeholder="出场时机" style="width: 160px;" />
                  <el-button text type="danger" @click="row.draft.items.splice(i, 1); touch(row)">删除</el-button>
                </div>
              </el-form-item>
              <el-form-item><el-button text type="primary" @click="row.draft.items.push({ text: '', cue: '' }); touch(row)">+ 加一条</el-button></el-form-item>
            </template>
          </el-form>
          <div v-if="row.scene && !row.dirty" style="color: #c0c4cc; font-size: 12px;">当前模板:{{ typeLabel(row.scene.type) }}</div>
        </div>
      </div>
    </el-card>
  </div>
</template>
