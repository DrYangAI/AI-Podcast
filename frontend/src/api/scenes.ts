import apiClient from './client'

export type SceneType = 'slide' | 'title' | 'compare' | 'bars' | 'stat' | 'bullets' | 'diagram'

// 分镜内容随模板不同字段不同,这里保持宽松类型,由编辑器按 type 渲染表单
export type Scene = { type: SceneType; [key: string]: any }

export interface SceneSegment {
  id: string
  order: number
  text: string
  duration: number | null
  image_url: string | null
  scene: Scene | null
}

export const scenesApi = {
  types() {
    return apiClient.get<{ type: SceneType; label: string }[]>('/scene-types')
  },
  list(projectId: string) {
    return apiClient.get<{ engine: string; segments: SceneSegment[] }>(`/projects/${projectId}/scenes`)
  },
  save(projectId: string, segmentId: string, scene: Scene | null) {
    return apiClient.put(`/projects/${projectId}/segments/${segmentId}/scene`, { scene })
  },
  plan(projectId: string, overwrite: boolean) {
    return apiClient.post<{ segments: number; changed: number; animated: number }>(
      `/projects/${projectId}/scenes/plan`, { overwrite }, { timeout: 300000 },
    )
  },
  // 机制图解:regenerateImage=true 重画插画,false 只重新定位标注
  art(projectId: string, segmentId: string, regenerateImage: boolean) {
    return apiClient.post<{ scene: Scene }>(
      `/projects/${projectId}/segments/${segmentId}/scene/art`, { regenerate_image: regenerateImage }, { timeout: 180000 },
    )
  },
  // 让 AI 把这一段改成插画图解并直接画出来
  illustrate(projectId: string, segmentId: string) {
    return apiClient.post<{ scene: Scene }>(
      `/projects/${projectId}/segments/${segmentId}/scene/illustrate`, {}, { timeout: 180000 },
    )
  },
  preview(projectId: string, segmentId: string) {
    return apiClient.post<{ url: string }>(
      `/projects/${projectId}/segments/${segmentId}/scene/preview`, {}, { timeout: 120000 },
    )
  },
}
