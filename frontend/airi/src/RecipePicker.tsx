import { useState } from 'react'
import type { FormEvent } from 'react'
import { ingredients, matchRecipes, portionNutrition } from './recipes'
import type { Language, Translate } from './preferences'
import './RecipePicker.css'

const groupSize = 5

export default function RecipePicker({ t, language }: { t: Translate; language: Language }) {
  const [results, setResults] = useState<ReturnType<typeof matchRecipes> | null>(null)
  const [batch, setBatch] = useState(0)
  const locale = language === 'ru' ? 0 : 1
  const format = new Intl.NumberFormat(language, { maximumFractionDigits: 1 })
  const start = batch * groupSize

  function select(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const fields = new FormData(event.currentTarget)
    setResults(matchRecipes(String(fields.get('available') ?? ''), String(fields.get('excluded') ?? '')))
    setBatch(0)
  }

  return <section className="panel recipe-picker" aria-labelledby="recipes-heading">
    <div className="recipe-intro">
      <h2 id="recipes-heading">{t('Что приготовить из того, что есть?')}</h2>
      <p>{t('Перечислите продукты, и мы подберём до пяти рецептов. Можно исключить ингредиенты.')}</p>
    </div>
    <form className="recipe-form" onSubmit={select}>
      <div className="recipe-fields">
        <label>
          <span>{t('Какие продукты есть')}</span>
          <textarea name="available" rows={2} maxLength={500} required placeholder={t('Например: рис, яйца, помидоры, яблоки')} />
        </label>
        <label>
          <span>{t('Что исключить')}</span>
          <textarea name="excluded" rows={2} maxLength={500} placeholder={t('Например: молочные продукты, орехи')} />
        </label>
      </div>
      <button className="primary" type="submit">{t('Подобрать рецепты')}</button>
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
              {batch > 0 && <button className="secondary" type="button" onClick={() => setBatch(batch - 1)}>{t('Предыдущие рецепты')}</button>}
              {start + groupSize < results.matches.length &&
                <button className="secondary" type="button" onClick={() => setBatch(batch + 1)}>{t('Другие рецепты')}</button>}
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
                  <p className="recipe-availability">{missing === 0 ? t('Все продукты есть') : `${t('Не хватает продуктов')} · ${missing}`}</p>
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
