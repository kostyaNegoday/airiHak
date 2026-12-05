import { useState } from 'react'
import { fruits } from './api'
import type { Scene } from './api'
import type { Language, Translate } from './preferences'

// USDA National Nutrient Database for Standard Reference, Legacy Release (2018).
// Per 100 g edible portion: kcal, protein, fat, carbohydrate (g).
const reference = {
  apple: { id: 171688, values: [52, 0.26, 0.17, 13.81] },
  banana: { id: 173944, values: [89, 1.09, 0.33, 22.84] },
  pear: { id: 169118, values: [57, 0.36, 0.14, 15.23] },
  orange: { id: 169097, values: [47, 0.94, 0.12, 11.75] },
} as const
const source = 'https://fdc.nal.usda.gov/download-datasets/'
const version = 'USDA SR Legacy 2018'
type Masses = Partial<Record<keyof Scene['counts'], string>>

function parseMass(value: string | undefined): number | null {
  if (!value?.trim() || !/^\d+(?:[.,]\d+)?$/.test(value.trim())) return null
  const mass = Number(value.trim().replace(',', '.'))
  // Bound arithmetic too: even very large finite inputs must not overflow totals.
  return Number.isFinite(mass) && mass >= 0 && mass <= 1e9 ? mass : null
}

type FruitKey = keyof Scene['counts']
function readSaved(scene: Scene): { masses: Masses; selected: FruitKey[] } {
  const defaults = { masses: {}, selected: fruits.filter(fruit => scene.counts[fruit.key] > 0).map(fruit => fruit.key) }
  try {
    const saved = JSON.parse(localStorage.getItem(`airi.nutrition.${scene.id}`) ?? 'null')
    if (saved?.version !== version || saved?.source !== source) return defaults
    return {
      masses: Object.fromEntries(fruits.flatMap(({ key }) => typeof saved.masses?.[key] === 'string'
        ? [[key, saved.masses[key]]] : [])),
      selected: Array.isArray(saved.selected)
        ? fruits.filter(fruit => saved.selected.includes(fruit.key)).map(fruit => fruit.key)
        : defaults.selected,
    }
  } catch { return defaults }
}

export default function Nutrition({ scene, language, t }: { scene: Scene; language: Language; t: Translate }) {
  const [saved, setSaved] = useState(() => readSaved(scene))
  const { masses, selected } = saved
  const [storageFailed, setStorageFailed] = useState(false)
  const detected = fruits.filter(fruit => scene.counts[fruit.key] > 0)
  if (!detected.length) return null
  const format = (value: number) => value.toLocaleString(language === 'ru' ? 'ru-RU' : 'en', { maximumFractionDigits: 2 })
  const nutrients = (values: readonly number[]) => `${format(values[0])} ${t('ккал')} · ${t('Б')}: ${format(values[1])} ${t('г')} · ${t('Ж')}: ${format(values[2])} ${t('г')} · ${t('У')}: ${format(values[3])} ${t('г')}`
  const rows = fruits.filter(fruit => selected.includes(fruit.key)).map(fruit => {
    const mass = parseMass(masses[fruit.key])
    return { fruit, mass, values: mass === null ? null : reference[fruit.key].values.map(value => value * mass / 100) }
  })
  const completed = rows.filter(row => row.values !== null)
  const total = completed.reduce((sum, row) => sum.map((value, index) => value + row.values![index]), [0, 0, 0, 0])

  function persist(next: typeof saved) {
    setSaved(next)
    try {
      localStorage.setItem(`airi.nutrition.${scene.id}`, JSON.stringify({ version, source, reference, ...next }))
      setStorageFailed(false)
    } catch { setStorageFailed(true) }
  }

  function update(key: FruitKey, value: string) {
    persist({ selected, masses: { ...masses, [key]: value } })
  }

  return <details className="nutrition">
    <summary>{t('Примерное КБЖУ')}</summary>
    <p>{t('Введите общую съедобную массу каждого вида. Количество на фото не определяет массу.')}</p>
    <p>{t('Белки (Б), жиры (Ж), углеводы (У). Оценка по справочнику, состав плодов различается.')}</p>
    <details className="nutrition-types">
      <summary>{t('Уточнить виды для расчёта')}</summary>
      <fieldset>
        <legend>{t('Только для КБЖУ; распознавание не меняется.')}</legend>
        {fruits.map(fruit => <label key={fruit.key}>
          <input type="checkbox" checked={selected.includes(fruit.key)} onChange={event => {
            persist({ masses, selected: event.currentTarget.checked
              ? [...selected, fruit.key] : selected.filter(key => key !== fruit.key) })
          }} />{t(fruit.label)}
        </label>)}
      </fieldset>
    </details>
    {rows.map(({ fruit, mass, values }) => {
      const inputId = `mass-${scene.id}-${fruit.key}`
      const invalid = Boolean(masses[fruit.key]?.trim()) && mass === null
      return <div className="nutrition-row" key={fruit.key}>
        <label htmlFor={inputId}>{t(fruit.label)} · {t('съедобная масса, г')}</label>
        <input id={inputId} type="text" inputMode="decimal" value={masses[fruit.key] ?? ''}
          aria-invalid={invalid} aria-describedby={`${inputId}-reference${invalid ? ` ${inputId}-error` : ''}`}
          placeholder="—" onChange={event => update(fruit.key, event.currentTarget.value)} />
        <small id={`${inputId}-reference`}>{t('На 100 г')}: {nutrients(reference[fruit.key].values)} · FDC {reference[fruit.key].id}</small>
        {invalid && <small id={`${inputId}-error`} className="nutrition-error">{t('Введите число от 0 до 1 000 000 000 г.')}</small>}
        <output>{values ? nutrients(values) : t('Масса не указана')}</output>
      </div>
    })}
    <div className="nutrition-total" aria-live="polite">
      <strong>{!rows.length ? t('Выберите виды для расчёта') : completed.length === rows.length ? t('Примерный итог') : t('Частичный итог — только введённая масса')}</strong>
      <p>{completed.length ? nutrients(total) : '—'}</p>
    </div>
    <p><a href={source} target="_blank" rel="noreferrer">USDA FoodData Central · SR Legacy 2018</a></p>
    <p>{t('Масса и справочник сохраняются только в этом браузере для этой сцены; в JSON-экспорт не входят.')}</p>
    {storageFailed && <p role="status">{t('Браузер не сохранил массу. Расчёт доступен до закрытия сцены.')}</p>}
  </details>
}
