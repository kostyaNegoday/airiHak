import { fruits } from './api'
import type { Scene } from './api'

const saved = new Map<string, Scene>()
const drafts = new Map<string, Scene>()

function readPhoto(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(String(reader.result))
    reader.onerror = () => reject(new Error('Не удалось прочитать файл.'))
    reader.readAsDataURL(file)
  })
}

export const mock = {
  async detect(file: File): Promise<Scene> {
    const scenario = new URLSearchParams(location.search).get('mock')
    if (scenario === 'error') throw new Error('Тестовый ответ: модель временно недоступна.')

    const url = await readPhoto(file)
    const photo = new Image()
    photo.src = url
    await photo.decode().catch(() => { throw new Error('Не удалось прочитать изображение.') })
    const width = photo.naturalWidth
    const height = photo.naturalHeight
    const counts = { apple: 0, banana: 0, pear: 0, orange: 0 }
    const ids = [0, 1, 2, 3] as const
    const detections = scenario === 'empty' ? [] : ids.map(class_id => {
      const fruit = fruits[class_id]
      counts[fruit.key] += 1
      const x = width * (.05 + (class_id % 2) * .5)
      const y = height * (.15 + Math.floor(class_id / 2) * .45)
      return {
        id: crypto.randomUUID(), class_id, class_name: fruit.key, confidence: .9,
        bbox_xyxy: [x, y, x + width * .35, y + height * .25] as Scene['detections'][number]['bbox_xyxy'],
      }
    })
    // Mock intentionally omits fruit_report to exercise older-scene fallback.
    const scene: Scene = {
      id: crypto.randomUUID(), created_at: new Date().toISOString(), saved_at: null,
      status: 'draft', image: { url, width, height }, detections, counts,
      inference: { model_sha256: '0'.repeat(64), config_sha256: '0'.repeat(64), confidence_threshold: .4, duration_ms: 0, supported_classes: ['apple', 'banana', 'pear', 'orange'] },
      expected_counts: null, comparison: null,
    }
    drafts.set(scene.id, scene)
    return scene
  },

  async save(id: string): Promise<Scene> {
    const previous = await mock.detail(id)
    if (previous.status === 'saved') return previous
    // Mock intentionally omits fruit_report to exercise older-scene fallback.
    const scene: Scene = { ...previous, status: 'saved', saved_at: new Date().toISOString() }
    saved.set(id, scene)
    drafts.delete(id)
    return scene
  },

  async list(offset: number, limit: number) {
    const items = [...saved.values()].sort((a, b) =>
      (b.saved_at ?? '').localeCompare(a.saved_at ?? '') || a.id.localeCompare(b.id))
    return { items: items.slice(offset, offset + limit), total: items.length }
  },

  async detail(id: string) {
    const scene = saved.get(id) ?? drafts.get(id)
    if (!scene) throw new Error('Запись не найдена.')
    return scene
  },

  async export(ids?: string[]) {
    const { items } = await mock.list(0, saved.size)
    const wanted = new Set(ids ?? items.map(scene => scene.id))
    const selected = items.filter(scene => wanted.has(scene.id))
    if (wanted.size !== selected.length || (ids && !wanted.size)) throw new Error('Выберите сохранённые сцены.')
    return new Blob([JSON.stringify({ schema_version: 1, items: selected }, null, 2)], { type: 'application/json' })
  },
}
