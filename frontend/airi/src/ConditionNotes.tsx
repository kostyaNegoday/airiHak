import { useState } from 'react'
import { fruits, imageUrl } from './api'
import type { Scene } from './api'
import type { Translate } from './preferences'

const ripeness = ['Не указано', 'Незрелый', 'Спелый', 'Перезрелый'] as const
const defects = ['Не указано', 'Без видимых следов', 'Повреждение', 'Видимая плесень', 'Признаки порчи'] as const
type Note = { ripeness: number; defects: number }
type Notes = Record<string, Note>
const storageKey = (id: string) => `airi.condition.${id}`

function readNotes(scene: Scene): Notes {
  try {
    const saved = JSON.parse(localStorage.getItem(storageKey(scene.id)) ?? '{}')
    return Object.fromEntries(scene.detections.flatMap(item => {
      const note = saved[item.id]
      return note && Number.isInteger(note.ripeness) && note.ripeness >= 0 && note.ripeness < ripeness.length
        && Number.isInteger(note.defects) && note.defects >= 0 && note.defects < defects.length
        ? [[item.id, note]] : []
    }))
  } catch { return {} }
}

export default function ConditionNotes({ scene, t }: { scene: Scene; t: Translate }) {
  const [selectedId, setSelectedId] = useState(scene.detections[0]?.id ?? '')
  const [notes, setNotes] = useState<Notes>(() => readNotes(scene))
  const [storageFailed, setStorageFailed] = useState(false)
  const selected = scene.detections.find(item => item.id === selectedId)
  if (!selected) return null
  const note = notes[selected.id] ?? { ripeness: 0, defects: 0 }
  const [x1, y1, x2, y2] = selected.bbox_xyxy
  const prefix = `condition-${scene.id}`
  const occurrences: Partial<Record<keyof Scene['counts'], number>> = {}
  const labelled = scene.detections.map(item => {
    const number = (occurrences[item.class_name] ?? 0) + 1
    occurrences[item.class_name] = number
    return { item, label: `${t(fruits[item.class_id].singular)} ${number}` }
  })
  const selectedLabel = labelled.find(row => row.item.id === selected.id)!.label

  function update(field: keyof Note, value: string) {
    const next = { ...notes, [selectedId]: { ...note, [field]: Number(value) } }
    setNotes(next)
    try {
      localStorage.setItem(storageKey(scene.id), JSON.stringify(next))
      setStorageFailed(false)
    } catch { setStorageFailed(true) }
  }

  return <details className="condition-notes">
    <summary>{t('Состояние плодов · вручную')}</summary>
    <p>{t('Автоматическая оценка пока недоступна. Выберите плод и отметьте то, что видно на фото.')}</p>
    <label htmlFor={`${prefix}-specimen`}>{t('Плод на фото')}</label>
    <select id={`${prefix}-specimen`} value={selected.id} onChange={event => setSelectedId(event.currentTarget.value)}>
      {labelled.map(({ item, label }) => <option key={item.id} value={item.id}>{label}</option>)}
    </select>
    <svg className="condition-crop" viewBox={`${x1} ${y1} ${x2 - x1} ${y2 - y1}`} role="img"
      aria-label={`${t('Фрагмент фото')}: ${selectedLabel}`}>
      <clipPath id={`${prefix}-crop`}><rect x={x1} y={y1} width={x2 - x1} height={y2 - y1} /></clipPath>
      <image href={imageUrl(scene.image.url)} width={scene.image.width} height={scene.image.height}
        clipPath={`url(#${prefix}-crop)`} />
    </svg>
    <label htmlFor={`${prefix}-ripeness`}>{t('Спелость · вручную')}</label>
    <select id={`${prefix}-ripeness`} value={note.ripeness} onChange={event => update('ripeness', event.currentTarget.value)}>
      {ripeness.map((label, index) => <option key={label} value={index}>{t(label)}</option>)}
    </select>
    <label htmlFor={`${prefix}-defects`}>{t('Видимые дефекты · вручную')}</label>
    <select id={`${prefix}-defects`} value={note.defects} onChange={event => update('defects', event.currentTarget.value)}>
      {defects.map((label, index) => <option key={label} value={index}>{t(label)}</option>)}
    </select>
    <p>{t('Заметки описывают внешний вид и не определяют пригодность в пищу.')}</p>
    <p>{t('Заметки сохраняются только в этом браузере для этого плода; в JSON-экспорт не входят.')}</p>
    {storageFailed && <p role="status">{t('Браузер не сохранил заметки. Они доступны до закрытия сцены.')}</p>}
  </details>
}
