import { fruits } from './api'
import { dailyTotals, remainingGrams } from './fruitTracking'
import type { DailyEntry, FruitPlan } from './fruitTracking'
import type { Translate } from './preferences'

export default function DailyFruit({ entries, plan, onRemove, t }: {
  entries: DailyEntry[]
  plan: FruitPlan | null
  onRemove: (id: string) => void
  t: Translate
}) {
  const totals = dailyTotals(entries)
  const total = Object.values(totals).reduce((sum, count) => sum + count, 0)

  return <section className="panel daily-fruit" aria-labelledby="daily-fruit-heading">
    <div className="panel-heading">
      <div>
        <h2 id="daily-fruit-heading">{t('Дневная сводка фруктов')}</h2>
        <p>{t('Сюда автоматически попадают результаты распознавания за сегодня.')}</p>
      </div>
      <span className="daily-total" role="status">{t('Всего на фото')} · {total}</span>
    </div>
    <dl className="counts daily-counts">
      {fruits.map(fruit => <div key={fruit.key} className="count">
        <dt>{t(fruit.label)}</dt><dd>{totals[fruit.key]} {t('шт.')}</dd>
      </div>)}
    </dl>
    {entries.length === 0 ? <p>{t('Сегодня пока нет распознанных фото.')}</p> :
      <details className="daily-photos">
        <summary>{t('Учтённые фото')} · {entries.length}</summary>
        <ul className="scene-list">
          {entries.map(entry => <li key={entry.id}>
            <span>{entry.filename}</span>
            <span>{Object.values(entry.counts).reduce((sum, count) => sum + count, 0)} {t('шт.')}</span>
            <button type="button" className="secondary" aria-label={`${t('Убрать из сводки')} · ${entry.filename}`}
              onClick={() => onRemove(entry.id)}>{t('Убрать из сводки')}</button>
          </li>)}
        </ul>
      </details>}
    {plan && <section className="daily-remainder" aria-labelledby="daily-remainder-heading">
      <h3 id="daily-remainder-heading">{t('Сколько ещё по плану')}</h3>
      <p>{t('Остаток рассчитан по фруктам на фото. Их вес оценён по справочным порциям FDA, поэтому считайте его приблизительным. Уберите из сводки повторы и фото того, что вы не съели.')}</p>
      <dl className="counts daily-counts">
        {fruits.map(fruit => {
          const target = plan[fruit.key]
          return target === undefined ? null : <div key={fruit.key} className="count">
            <dt>{t(fruit.label)}</dt><dd>≈ {remainingGrams(target, totals[fruit.key], fruit.key)} {t('г')}</dd>
          </div>
        })}
      </dl>
    </section>}
  </section>
}
