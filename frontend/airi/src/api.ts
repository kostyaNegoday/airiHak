export const fruits = [
  { key: 'apple', label: 'Яблоки', singular: 'Яблоко', color: '#c68279' },
  { key: 'banana', label: 'Бананы', singular: 'Банан', color: '#d3ae6e' },
  { key: 'pear', label: 'Груши', singular: 'Груша', color: '#9aaf86' },
  { key: 'orange', label: 'Апельсины', singular: 'Апельсин', color: '#ce9777' },
] as const

export type Counts = Record<(typeof fruits)[number]['key'], number>
type NutritionValues = { mass_g: number; kcal: number; protein_g: number; fat_g: number; carbs_g: number }
export type Scene = {
  fruit_report?: {
    rows: (NutritionValues & { class_name: keyof Counts; count: number })[]
    total: NutritionValues
    condition: { class_name: keyof Counts; ordinal: number; status: 'green_peel' | 'yellow_peel' | 'suspected_spoilage' | 'unknown' }[]
    mass_basis: 'usda_typical_edible_portion'
  }
  id: string
  created_at: string
  saved_at: string | null
  status: 'draft' | 'saved'
  image: { url: string; width: number; height: number }
  detections: {
    id: string
    class_id: 0 | 1 | 2 | 3
    class_name: keyof Counts
    confidence: number
    bbox_xyxy: [number, number, number, number]
  }[]
  counts: Counts
  inference: {
    model_sha256: string
    config_sha256: string
    confidence_threshold: number
    duration_ms: number
    supported_classes?: (keyof Counts)[]
  }
  expected_counts: null
  comparison: null
}

const scenario = new URLSearchParams(window.location.search).get('mock')
export const mockMode = import.meta.env.DEV && ['mixed', 'empty', 'error'].includes(scenario ?? '')

const origin = import.meta.env.VITE_API_ORIGIN || window.location.origin
export const imageUrl = (path: string) => new URL(path, origin).href

const errors: Record<string, string> = {
  invalid_image: 'Не удалось прочитать изображение. Выберите другой файл.',
  unsupported_image: 'Поддерживаются только файлы JPEG и PNG.',
  upload_too_large: 'Фото превышает лимит в 15 МиБ или 25 мегапикселей.',
  model_not_ready: 'Модель пока недоступна. Повторите попытку позже.',
  storage_unavailable: 'Хранилище недоступно. Повторите попытку позже.',
  scene_not_found: 'Запись не найдена. Обновите историю.',
}

async function request(path: string, init?: RequestInit) {
  let response: Response
  try {
    response = await fetch(new URL(path, origin), init)
  } catch (error) {
    if (init?.signal?.aborted) throw error
    throw new Error('Не удалось подключиться к серверу. Повторите попытку позже.', { cause: error })
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null)
    const code = body?.error?.code ?? ''
    if (response.status >= 500) {
      throw new Error(errors[code] || 'Сервис временно недоступен. Повторите попытку позже.')
    }
    throw new Error(errors[code] || body?.error?.message || 'Сервер отклонил запрос.')
  }
  if (!response.headers.get('content-type')?.includes('application/json')) {
    throw new Error('Сервер вернул неожиданный ответ. Проверьте подключение к API.')
  }
  return response
}

function json(body: object): RequestInit {
  return { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }
}

export const api = {
  async detect(file: File): Promise<Scene> {
    if (mockMode) return (await import('./mock')).mock.detect(file)
    const body = new FormData()
    body.append('file', file)
    return (await request('/api/detections', { method: 'POST', body })).json()
  },
  async save(id: string): Promise<Scene> {
    if (mockMode) return (await import('./mock')).mock.save(id)
    return (await request(`/api/scenes/${encodeURIComponent(id)}/save`, json({}))).json()
  },
  async list(offset: number, limit: number, signal: AbortSignal): Promise<{ items: Scene[]; total: number }> {
    if (mockMode) return (await import('./mock')).mock.list(offset, limit)
    return (await request(`/api/scenes?limit=${limit}&offset=${offset}`, { signal })).json()
  },
  async detail(id: string, signal: AbortSignal): Promise<Scene> {
    if (mockMode) return (await import('./mock')).mock.detail(id)
    return (await request(`/api/scenes/${encodeURIComponent(id)}`, { signal })).json()
  },
  async download(ids?: string[]) {
    const file = mockMode
      ? await (await import('./mock')).mock.export(ids)
      : await (await request('/api/exports', json(ids ? { ids, format: 'json' } : { all: true, format: 'json' }))).blob()
    const url = URL.createObjectURL(file)
    const link = document.createElement('a')
    link.href = url
    link.download = 'airi-scenes.json'
    link.click()
    window.setTimeout(() => URL.revokeObjectURL(url), 1000)
  },
}

export function errorMessage(error: unknown) {
  return error instanceof Error ? error.message : 'Произошла ошибка. Повторите попытку.'
}
