import { useEffect, useRef, useState } from 'react'
import { fruits, mockMode } from './api'
import type { Counts, Scene } from './api'

type Fruit = keyof Counts
export type SurveyAnswers = { age: number; excluded: Set<Fruit>; hasOtherAllergies: boolean }
export type FruitPlan = Partial<Counts>
export type DailyEntry = { id: string; filename: string; counts: Counts }
type DailyLog = { date: string; entries: DailyEntry[] }

const key = mockMode ? 'airi.dailyFruit.mock' : 'airi.dailyFruit'
export const standardWeight: Counts = { apple: 242, banana: 126, pear: 166, orange: 154 }

export function surveyOptions(answers: SurveyAnswers) {
  return answers.hasOtherAllergies ? [] : fruits.filter(fruit => !answers.excluded.has(fruit.key))
}

export function fruitPlan(answers: SurveyAnswers | null): FruitPlan | null {
  if (!answers || answers.age < 18) return null
  const options = surveyOptions(answers)
  if (!options.length) return null

  // Two 80 g adult portions form an example, separate from the WHO combined target.
  const share = Math.floor(160 / options.length)
  const remainder = 160 % options.length
  const grams: FruitPlan = {}
  options.forEach((fruit, index) => {
    grams[fruit.key] = share + (index < remainder ? 1 : 0)
  })
  return grams
}

function localDate(date = new Date()) {
  return [date.getFullYear(), date.getMonth() + 1, date.getDate()]
    .map(part => String(part).padStart(2, '0')).join('-')
}

function isEntry(value: unknown): value is DailyEntry {
  if (!value || typeof value !== 'object') return false
  const entry = value as Partial<DailyEntry>
  return typeof entry.id === 'string' && typeof entry.filename === 'string' && fruits.every(({ key }) => {
    const count = entry.counts?.[key]
    return typeof count === 'number' && Number.isSafeInteger(count) && count >= 0
  })
}

function readLog(date: string): DailyLog {
  try {
    const saved = JSON.parse(localStorage.getItem(key) ?? 'null')
    if (saved?.date === date && Array.isArray(saved.entries)) {
      return { date, entries: saved.entries.filter(isEntry) }
    }
  } catch {
    // A disabled or unreadable local store starts with an empty daily log.
  }
  return { date, entries: [] }
}

export function dailyTotals(entries: DailyEntry[]): Counts {
  const counts: Counts = { apple: 0, banana: 0, pear: 0, orange: 0 }
  for (const entry of entries) {
    for (const { key } of fruits) counts[key] += entry.counts[key]
  }
  return counts
}

export function remainingGrams(target: number, count: number, fruit: Fruit) {
  return Math.max(0, target - count * standardWeight[fruit])
}

export function useDailyFruit() {
  const current = useRef<DailyLog | null>(null)
  const [log, setLog] = useState(() => readLog(localDate()))

  useEffect(() => {
    current.current = log
  }, [log])

  useEffect(() => {
    function refreshDate() {
      const date = localDate()
      if (current.current?.date === date) return
      const next = readLog(date)
      current.current = next
      setLog(next)
    }

    function sync(event: StorageEvent) {
      if (event.key !== key && event.key !== null) return
      const next = readLog(localDate())
      current.current = next
      setLog(next)
    }

    const timer = window.setInterval(refreshDate, 1000)
    window.addEventListener('focus', refreshDate)
    window.addEventListener('storage', sync)
    return () => {
      window.clearInterval(timer)
      window.removeEventListener('focus', refreshDate)
      window.removeEventListener('storage', sync)
    }
  }, [])

  function update(change: (entries: DailyEntry[]) => DailyEntry[]) {
    const date = localDate()
    const previous = current.current?.date === date ? current.current : readLog(date)
    const next = { date, entries: change(previous.entries) }
    current.current = next
    setLog(next)
    try {
      localStorage.setItem(key, JSON.stringify(next))
    } catch {
      // The current tab continues tracking even without persistent storage.
    }
  }

  return {
    entries: log.entries,
    record(scene: Scene, filename: string) {
      update(entries => entries.some(entry => entry.id === scene.id)
        ? entries : [...entries, { id: scene.id, filename, counts: scene.counts }])
    },
    remove(id: string) {
      update(entries => entries.filter(entry => entry.id !== id))
    },
  }
}
