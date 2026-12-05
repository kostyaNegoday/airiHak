import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { fruits } from './api'
import { surveyOptions } from './fruitTracking'
import type { FruitPlan, SurveyAnswers } from './fruitTracking'
import type { Translate } from './preferences'

const vitamins = {
  apple: 'C, B6',
  banana: 'C, B6',
  pear: 'C, K',
  orange: 'C, B9',
} satisfies Record<(typeof fruits)[number]['key'], string>

const sources = [
  ['ВОЗ · Суточный ориентир', 'https://www.who.int/news/item/17-07-2023-who-updates-guidelines-on-fats-and-carbohydrates/'],
  ['NHS · Размер порции', 'https://www.nhs.uk/live-well/eat-well/5-a-day/portion-sizes/'],
  ['FDA · Состав фруктов', 'https://www.fda.gov/food/food-labeling-nutrition/raw-fruits-poster-text-version-accessible-version'],
  ['USDA · Состав яблока', 'https://www.aphis.usda.gov/sites/default/files/10_16101p.pdf#page=97'],
  ['USDA · Состав груши', 'https://fdc.nal.usda.gov/food-details/169118/nutrients'],
  ['FAO · Состав апельсина', 'https://www.fao.org/fileadmin/templates/food_composition/documents/FCT_10_2_14_final_version.pdf#page=105'],
  ['NIH · Витамин B6', 'https://ods.od.nih.gov/factsheets/VitaminB6-HealthProfessional/'],
] as const

export default function NutritionSurvey({ t, answers, plan, onAnswersChange }: {
  t: Translate
  answers: SurveyAnswers | null
  plan: FruitPlan | null
  onAnswersChange: (answers: SurveyAnswers | null) => void
}) {
  const [open, setOpen] = useState(false)
  const [formVersion, setFormVersion] = useState(0)
  const resultTitle = useRef<HTMLHeadingElement>(null)
  const ageField = useRef<HTMLInputElement>(null)

  useEffect(() => {
    if (open && answers) resultTitle.current?.focus()
    else if (open && formVersion > 0) ageField.current?.focus()
  }, [open, answers, formVersion])

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const fields = new FormData(event.currentTarget)
    const age = Number(fields.get('age'))
    onAnswersChange({
      age,
      excluded: new Set(fruits.filter(fruit => fields.has(fruit.key)).map(fruit => fruit.key)),
      hasOtherAllergies: Boolean(String(fields.get('otherAllergies') ?? '').trim()),
    })
  }

  const target = answers && answers.age >= 2 ? (answers.age < 6 ? 250 : answers.age < 10 ? 350 : 400) : null
  const options = answers ? surveyOptions(answers) : []

  return <section className="panel nutrition-panel" aria-labelledby="nutrition-heading">
    <h2 id="nutrition-heading">
      <button type="button" className="nutrition-toggle" aria-expanded={open} aria-controls="nutrition-content"
        aria-labelledby="nutrition-title nutrition-action" aria-describedby="nutrition-description"
        onClick={() => setOpen(value => !value)}>
        <span className="nutrition-intro">
          <span id="nutrition-title">{t('Узнайте больше о фруктах в своём рационе')}</span>
          <span id="nutrition-description" className="nutrition-description">
            {t('Короткая анкета покажет дневной ориентир, примеры порций и витамины в разных фруктах.')}
          </span>
        </span>
        <span id="nutrition-action" className="nutrition-action">
          {t(open ? 'Свернуть анкету' : answers ? 'Развернуть анкету' : 'Заполнить анкету')}
          <span className="nutrition-chevron" aria-hidden="true" />
        </span>
      </button>
    </h2>
    <div id="nutrition-content" hidden={!open}>
      <form className="nutrition-form" key={formVersion} hidden={Boolean(answers)} onSubmit={submit}>
        <div className="nutrition-fields">
          <label>{t('Возраст, лет')}<input ref={ageField} type="number" name="age" min="0" max="125" step="1" required /></label>
          <label>{t('Пол')}<select name="sex" defaultValue="" required>
            <option value="" disabled>{t('Выберите вариант')}</option>
            <option value="female">{t('Женский')}</option>
            <option value="male">{t('Мужской')}</option>
            <option value="unspecified">{t('Не указывать')}</option>
          </select></label>
          <label>{t('Рост, см')}<input type="number" name="height" min="1" step="0.1" required /></label>
          <label>{t('Вес, кг')}<input type="number" name="weight" min="0.1" step="0.1" required /></label>
        </div>
        <fieldset className="nutrition-allergies">
          <legend>{t('Пищевые аллергии')}</legend>
          <p>{t('Отметьте фрукты, которые вам нельзя. Если таких нет, оставьте поля пустыми.')}</p>
          <div className="options">
            {fruits.map(fruit => <label key={fruit.key}>
              <input type="checkbox" name={fruit.key} />{t(fruit.label)}
            </label>)}
          </div>
          <label className="other-allergies">{t('Другие пищевые аллергии (необязательно)')}
            <textarea name="otherAllergies" rows={2} maxLength={500} />
          </label>
        </fieldset>
        <p className="nutrition-form-note">{t('Для ориентира ВОЗ используется возраст, а для списка фруктов — аллергии. Пол, рост и вес не меняют этот ориентир. Данные остаются на этой странице.')}</p>
        <button type="submit" className="primary">{t('Показать рекомендации')}</button>
      </form>
      {answers && <section className="nutrition-result" aria-labelledby="nutrition-result-heading">
        <h3 ref={resultTitle} tabIndex={-1} id="nutrition-result-heading">{t('Рекомендации и витамины')}</h3>
        <div className="nutrition-target">
          {target === null ? <p>{t('Для детей младше 2 лет этот ориентир не применяется. Порции и продукты лучше обсудить с педиатром.')}</p> : <>
            <strong>≥ {target} {t('г фруктов и овощей в день')}</strong>
            <p>{t('Ориентир ВОЗ для вашей возрастной группы. Это общий объём фруктов и овощей вместе.')}</p>
          </>}
        </div>
        {plan ? <div>
          <h3>{t('Пример порций фруктов на день')}</h3>
          <p>{t('Вариант на две взрослые порции. Выбирайте привычные фрукты, которые переносите, и добавляйте овощи в течение дня.')}</p>
          <dl className="counts daily-counts">
            {options.map(fruit => <div key={fruit.key} className="count">
              <dt>{t(fruit.label)}</dt><dd>{plan[fruit.key]} {t('г')}</dd>
            </div>)}
          </dl>
        </div> : options.length > 0 && target !== null &&
          <p>{t('Для ребёнка размер порции зависит от возраста и аппетита. Ориентир выше относится к общему объёму фруктов и овощей.')}</p>}
        {answers.hasOtherAllergies ? <p>{t('Вы указали другие аллергии. Анкета не может проверить их совместимость с фруктами, поэтому варианты не предлагаются.')}</p> :
          options.length === 0 ? <p>{t('По указанным ограничениям в списке не осталось вариантов.')}</p> :
          <div>
            <h3>{t('Некоторые витамины в сырых фруктах')}</h3>
            <dl className="counts">
              {options.map(fruit => <div key={fruit.key} className="count">
                <dt>{t(fruit.label)}</dt><dd>{vitamins[fruit.key]}</dd>
              </div>)}
            </dl>
          </div>}
        <p>{t('Фрукты дают часть нужных витаминов. Чтобы получать остальные, нужен разнообразный рацион.')}</p>
        <div className="nutrition-sources">
          {sources.map(([label, url]) => <a key={url} href={url} target="_blank" rel="noopener noreferrer">{t(label)}</a>)}
        </div>
        <button type="button" className="secondary" onClick={() => { onAnswersChange(null); setFormVersion(version => version + 1) }}>
          {t('Сбросить анкету')}
        </button>
      </section>}
    </div>
  </section>
}
