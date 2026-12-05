import { fruits } from './api'
import type { Scene } from './api'
import type { Language, Translate } from './preferences'

export default function FruitReport({ scene, language, t }: { scene: Scene; language: Language; t: Translate }) {
  const report = scene.fruit_report
  if (!report) return <p className="result-note">{t('Автоматический отчёт для этой сцены недоступен.')}</p>
  if (!report.rows.length) return null
  const format = (value: number) => value.toLocaleString(language === 'ru' ? 'ru-RU' : 'en', { maximumFractionDigits: 1 })
  const nutrients = (row: typeof report.total) => `${format(row.kcal)} ${t('ккал')} · ${t('Б')}: ${format(row.protein_g)} ${t('г')} · ${t('Ж')}: ${format(row.fat_g)} ${t('г')} · ${t('У')}: ${format(row.carbs_g)} ${t('г')}`
  const unknown = report.condition.filter(item => item.status === 'unknown')
  return <details className="fruit-report" open>
    <summary>{t('Примерное КБЖУ и внешний вид')}</summary>
    <p>{t('Масса рассчитана по типичной съедобной порции USDA, а не измерена по фото. Размер плодов и состав различаются.')}</p>
    <dl className="fruit-report-rows">
      {report.rows.map(row => <div key={row.class_name}>
        <dt>{t(fruits.find(fruit => fruit.key === row.class_name)!.label)} · {row.count}</dt>
        <dd>≈ {format(row.mass_g)} {t('г')}<br />{nutrients(row)}</dd>
      </div>)}
    </dl>
    <div className="nutrition-total"><strong>{t('Примерный итог')} · ≈ {format(report.total.mass_g)} {t('г')}</strong><p>{nutrients(report.total)}</p></div>
    <p>{t('Белки (Б), жиры (Ж), углеводы (У).')}</p>
    <p><a href="https://fdc.nal.usda.gov/download-datasets/" target="_blank" rel="noreferrer">USDA FoodData Central · SR Legacy</a></p>
    <div className="fruit-report-condition">
      <strong>{t('Внешний вид')}</strong>
      <ul>{report.condition.filter(item => item.status !== 'unknown').map(item => <li key={`${item.class_name}-${item.ordinal}`}>
        <span className={`peel-cue ${item.status}`} aria-hidden="true" />
        {t(fruits.find(fruit => fruit.key === item.class_name)!.singular)} {item.ordinal}: {t(item.status === 'suspected_spoilage' ? 'Похоже на гнилой плод: сильно потемневшая кожура' : item.status === 'green_peel' ? 'Зелёная кожура' : 'Жёлтая кожура')}
      </li>)}
      {unknown.length > 0 && <li>{t('Внешний вид не определён')}: {unknown.length}</li>}</ul>
      <p>{t('Сильное потемнение может указывать на порчу, но по фото нельзя подтвердить состояние мякоти и безопасность еды.')}</p>
    </div>
  </details>
}
