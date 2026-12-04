import type { Preferences, Translate } from './preferences'

type Option<Value extends string> = { value: Value; label: string }

function Setting<Value extends string>({ name, label, value, options, onChange, hint }: {
  name: string
  label: string
  value: Value
  options: Option<Value>[]
  onChange: (value: Value) => void
  hint?: string
}) {
  return <fieldset className="setting" aria-describedby={hint ? name + '-hint' : undefined}>
    <legend>{label}</legend>
    {hint && <p id={name + '-hint'}>{hint}</p>}
    <div className="options">
      {options.map(option => <label key={option.value}>
        <input type="radio" name={name} value={option.value} checked={value === option.value}
          onChange={() => onChange(option.value)} />
        <span>{option.label}</span>
      </label>)}
    </div>
  </fieldset>
}

export default function Settings({ preferences, update, t }: {
  preferences: Preferences
  update: (next: Preferences) => void
  t: Translate
}) {
  return <>
    <header className="page-title"><h1>{t('Настройки')}</h1><p>{t('Настройте внешний вид приложения.')}</p></header>
    <div className="settings-grid">
      <Setting name="theme" label={t('Тема')} value={preferences.theme}
        onChange={theme => update({ ...preferences, theme })}
        options={[{ value: 'light', label: t('Светлая') }, { value: 'dark', label: t('Тёмная') }]} />
      <Setting name="language" label={t('Язык')} value={preferences.language}
        onChange={language => update({ ...preferences, language })}
        options={[{ value: 'ru', label: 'Русский' }, { value: 'en', label: 'English' }]} />
      <Setting name="text-size" label={t('Размер текста')} value={preferences.textSize}
        onChange={textSize => update({ ...preferences, textSize })}
        options={[{ value: 'small', label: t('Мелкий') }, { value: 'standard', label: t('Обычный') }, { value: 'large', label: t('Крупный') }]} />
      <Setting name="layout-size" label={t('Размер элементов')} value={preferences.layoutSize}
        onChange={layoutSize => update({ ...preferences, layoutSize })} hint={t('Меняет размер кнопок, карточек и отступов.')}
        options={[{ value: 'compact', label: t('Компактный') }, { value: 'standard', label: t('Обычный') }, { value: 'roomy', label: t('Просторный') }]} />
    </div>
  </>
}
