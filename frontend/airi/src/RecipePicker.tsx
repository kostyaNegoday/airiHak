import { useState } from 'react'
import type { FormEvent } from 'react'
import { ingredients, matchRecipes, portionNutrition } from './recipes'
import { fruits } from './api'
import type { Scene } from './api'
import type { Language, Translate } from './preferences'
import './RecipePicker.css'

const groupSize = 5

export default function RecipePicker({ t, language, scene }: {
  t: Translate
  language: Language
  scene: Scene | null
}) {
  const [submitted, setSubmitted] = useState(false)
  const [available, setAvailable] = useState('')
  const [excluded, setExcluded] = useState('')
  const [page, setPage] = useState({ sceneId: '', batch: 0 })
  const locale = language === 'ru' ? 0 : 1
  const format = new Intl.NumberFormat(language, { maximumFractionDigits: 1 })
  const detected = fruits.filter(fruit => (scene?.counts[fruit.key] ?? 0) > 0)
  const fromPhoto = detected.length > 0
  const sceneId = fromPhoto ? (scene?.id ?? '') : ''
  const batch = page.sceneId === sceneId ? page.batch : 0
  const start = batch * groupSize
  const results = fromPhoto || submitted ? matchRecipes(available, excluded, detected.map(fruit => fruit.key)) : null

  function goToBatch(next: number) {
    setPage({ sceneId, batch: next })
  }

  function select(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setSubmitted(true)
    goToBatch(0)
  }

  return <section className="panel recipe-picker" aria-labelledby="recipes-heading">
    <div className="recipe-intro">
      <h2 id="recipes-heading">{t(fromPhoto ? 'Что приготовить из этих фруктов?' : 'Что приготовить из того, что есть?')}</h2>
      {fromPhoto ? <p>{t('Фрукты с фото')} · {detected.map(fruit => ingredients[fruit.key].name[locale]).join(', ')}.
        {' '}{t('Сначала покажем блюда, для которых нужно докупить меньше всего.')}</p> :
        <p>{t('Перечислите продукты, и мы подберём до пяти рецептов. Можно исключить ингредиенты.')}</p>}
    </div>
    <form className="recipe-form" onSubmit={select}>
      <div className="recipe-fields">
        <label>
          <span>{t(fromPhoto ? 'Что ещё есть дома' : 'Какие продукты есть')}</span>
          <textarea name="available" rows={2} maxLength={500} required={!fromPhoto} value={available}
            onChange={event => { setAvailable(event.currentTarget.value); goToBatch(0) }} placeholder={t('Например: рис, яйца, помидоры, яблоки')} />
        </label>
        <label>
          <span>{t('Что исключить')}</span>
          <textarea name="excluded" rows={2} maxLength={500} value={excluded}
            onChange={event => { setExcluded(event.currentTarget.value); goToBatch(0) }} placeholder={t('Например: молочные продукты, орехи')} />
        </label>
      </div>
      {!fromPhoto && <button className="primary" type="submit">{t('Подобрать рецепты')}</button>}
    </form>
    {results && (results.unknown.length > 0 ?
      <p className="error" role="status">{t('Проверьте названия исключений. Не удалось распознать')}: {results.unknown.join(', ')}</p> :
      results.matches.length === 0 ?
        <p className="recipe-status" role="status">{t('Подходящих рецептов нет. Попробуйте добавить продукты или уточнить список исключений.')}</p> :
        <div className="recipe-results">
          <div className="recipe-results-header">
            <div>
              <h3>{t('Подходящие рецепты')}</h3>
              <p role="status">{start + 1}–{Math.min(start + groupSize, results.matches.length)} / {results.matches.length}</p>
            </div>
            {results.matches.length > groupSize && <div className="recipe-pagination">
              {batch > 0 && <button className="secondary" type="button" onClick={() => goToBatch(batch - 1)}>{t('Предыдущие рецепты')}</button>}
              {start + groupSize < results.matches.length &&
                <button className="secondary" type="button" onClick={() => goToBatch(batch + 1)}>{t('Другие рецепты')}</button>}
            </div>}
          </div>
          <div className="recipe-grid">
            {results.matches.slice(start, start + groupSize).map(({ recipe, index, missing }) => {
              const [kcal, protein, fat, carbs] = portionNutrition(recipe)
              return <article className="recipe-card" key={index}>
                <div className="recipe-photo" aria-hidden="true"
                  style={{ backgroundPosition: `${(index % 4) * 100 / 3}% ${Math.floor(index / 4) * 100 / 3}%` }} />
                <div className="recipe-card-body">
                  <h4>{recipe.title[locale]}</h4>
                  <p className="recipe-availability" data-complete={missing === 0}>{missing === 0 ? t('Все продукты есть') : `${t('Не хватает продуктов')} · ${missing}`}</p>
                  <dl className="recipe-macros" aria-label={t('Примерное КБЖУ на порцию')}>
                    <div><dt>{t('ккал')}</dt><dd>{Math.round(kcal)}</dd></div>
                    <div><dt>{t('Белки')}</dt><dd>{format.format(protein)} {t('г')}</dd></div>
                    <div><dt>{t('Жиры')}</dt><dd>{format.format(fat)} {t('г')}</dd></div>
                    <div><dt>{t('Углеводы')}</dt><dd>{format.format(carbs)} {t('г')}</dd></div>
                  </dl>
                  <h5>{t('Ингредиенты')}</h5>
                  <ul className="recipe-ingredients">
                    {recipe.portions.map(([id, grams]) => {
                      const available = results.available.has(id)
                      return <li key={id}><span>{ingredients[id].name[locale]} · {grams} {t('г')}</span>
                        {!available && <small>{t('докупить')}</small>}</li>
                    })}
                  </ul>
                  <h5>{t('Как приготовить')}</h5>
                  <p>{recipe.steps[locale]}</p>
                </div>
              </article>
            })}
          </div>
          <p className="recipe-note">
            {t('КБЖУ рассчитано приблизительно на одну порцию. Состав готовых продуктов сверяйте по этикетке.')}{' '}
            <a href="https://fdc.nal.usda.gov/" target="_blank" rel="noopener noreferrer">USDA FoodData Central</a>
          </p>
        </div>)}
  </section>
}
