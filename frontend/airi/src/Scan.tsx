import { useRef, useState } from 'react'
import RecipePicker, { PhotoRecipeSuggestions } from './RecipePicker'
import NutritionSurvey from './NutritionSurvey'
import DailyFruit from './DailyFruit'
import { fruitPlan, useDailyFruit } from './fruitTracking'
import type { SurveyAnswers } from './fruitTracking'
import { api, errorMessage } from './api'
import Camera from './Camera'
import FruitReport from './FruitReport'
import type { Scene } from './api'
import { Counts, SceneImage } from './Result'
import { translateError } from './preferences'
import type { Language, Translate } from './preferences'

const maxBytes = 15 * 1024 * 1024

export default function Scan({ language, t, cameraOpen, setCameraOpen }: {
  language: Language
  t: Translate
  cameraOpen: boolean
  setCameraOpen: (open: boolean) => void
}) {
  const [surveyAnswers, setSurveyAnswers] = useState<SurveyAnswers | null>(null)
  const daily = useDailyFruit()
  const plan = fruitPlan(surveyAnswers)
  const [showBoxes, setShowBoxes] = useState(false)
  const input = useRef<HTMLInputElement>(null)
  const busy = useRef(false)
  const [scene, setScene] = useState<Scene | null>(null)
  const [filename, setFilename] = useState('')
  const [phase, setPhase] = useState<'idle' | 'detecting' | 'saving'>('idle')
  const [error, setError] = useState('')
  const [dragging, setDragging] = useState(false)

  async function detect(file: File) {
    if (busy.current) return
    setCameraOpen(false)
    setError('')
    if (!/^(image\/jpeg|image\/png)$/.test(file.type) && (file.type || !/\.(jpe?g|png)$/i.test(file.name))) {
      setError('Выберите изображение в формате JPEG или PNG.')
      return
    }
    if (file.size === 0 || file.size > maxBytes) {
      setError(file.size ? 'Размер файла превышает 15 МиБ.' : 'Файл пуст. Выберите другое фото.')
      return
    }

    busy.current = true
    setPhase('detecting')
    try {
      const next = await api.detect(file)
      setScene(next)
      daily.record(next, file.name)
      setFilename(file.name)
      setShowBoxes(next.detections.length > 0)
    } catch (error) {
      setError(errorMessage(error))
    } finally {
      busy.current = false
      setPhase('idle')
    }
  }

  async function save() {
    if (!scene || scene.status !== 'draft' || busy.current) return
    busy.current = true
    setPhase('saving')
    setError('')
    try {
      setScene(await api.save(scene.id))
    } catch (error) {
      setError(errorMessage(error))
    } finally {
      busy.current = false
      setPhase('idle')
    }
  }

  return <>
    <header className="page-title">
      <h1>{t('Проверка выкладки')}</h1>
      <p>{t('Выберите фото или сделайте снимок, чтобы посчитать фрукты.')}</p>
    </header>
    <div className="workspace">
      <section className="panel preview" aria-labelledby="photo-heading">
        <div className="panel-heading">
          <h2 id="photo-heading">{t('Фото выкладки')}</h2>
          {scene && !cameraOpen && <div className="photo-actions">
            <label className="frame-toggle">
              <input type="checkbox" checked={showBoxes} onChange={event => setShowBoxes(event.currentTarget.checked)} />
              {t('Рамки')}
            </label>
            <button className="secondary" disabled={phase !== 'idle'} onClick={() => input.current?.click()}>{t('Заменить фото')}</button>
            <button className="secondary" disabled={phase !== 'idle'} onClick={() => setCameraOpen(true)}>{t('Открыть камеру')}</button>
          </div>}
        </div>
        <input ref={input} hidden type="file" accept=".jpg,.jpeg,.png,image/jpeg,image/png" onChange={event => {
          const file = event.currentTarget.files?.[0]
          event.currentTarget.value = ''
          if (file) void detect(file)
        }} />
        {cameraOpen ? <Camera t={t} onCapture={file => void detect(file)} onClose={() => setCameraOpen(false)} /> :
          scene ? <SceneImage t={t} key={scene.id + scene.image.url} scene={scene} showBoxes={showBoxes} /> :
          <div className={`drop-zone ${dragging ? 'dragging' : ''}`}
            onDragOver={event => { event.preventDefault(); if (!busy.current) setDragging(true) }}
            onDragLeave={event => { if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setDragging(false) }}
            onDrop={event => {
              event.preventDefault()
              setDragging(false)
              const file = event.dataTransfer.files[0]
              if (file) void detect(file)
            }}>
            <span className="drop-markers frame-markers" aria-hidden="true"><i /><i /><i /><i /></span>
            <strong>{phase === 'detecting' ? t('Обрабатываем фото…') : t('Перетащите фото сюда')}</strong>
            <p>{t('JPEG или PNG · до 15 МиБ')}</p>
            <div className="photo-actions">
              <button className="primary" disabled={phase !== 'idle'} onClick={() => input.current?.click()}>{t('Выбрать файл')}</button>
              <button className="secondary" disabled={phase !== 'idle'} onClick={() => setCameraOpen(true)}>{t('Открыть камеру')}</button>
            </div>
          </div>}
        {!cameraOpen && !filename && <p className="photo-tip">{t('Снимайте весь лоток при ровном освещении.')}</p>}
        {filename && <p className="filename">{filename}</p>}
      </section>
      <section className="panel result" aria-labelledby="result-heading" aria-busy={phase !== 'idle'}>
        <div className="panel-heading"><h2 id="result-heading">{t('Результат')}</h2></div>
        <Counts t={t} scene={scene} />
        {scene && <FruitReport scene={scene} language={language} t={t} />}
        <p className="result-status" role="status">
          {phase === 'detecting' ? t('Распознавание в процессе') :
            scene?.status === 'saved' ? t('Сцена сохранена в истории') :
            scene ? (scene.detections.length ? `${t('Всего обнаружено')} · ${scene.detections.length}` : t('На фото не обнаружено целевых фруктов')) :
            t('Здесь появятся результаты распознавания')}
        </p>
        <button className="primary" disabled={cameraOpen || !scene || scene.status === 'saved' || phase !== 'idle'} onClick={() => void save()}>
          {phase === 'saving' ? t('Сохраняем…') : scene?.status === 'saved' ? t('Сохранено') : t('Сохранить сцену')}
        </button>
      </section>
    </div>
    {error && <p className="error" role="alert">{translateError(language, error)}</p>}
    {scene && <PhotoRecipeSuggestions key={scene.id} t={t} language={language} scene={scene} />}
    <NutritionSurvey t={t} answers={surveyAnswers} plan={plan} onAnswersChange={setSurveyAnswers} />
    <DailyFruit t={t} entries={daily.entries} plan={plan} onRemove={daily.remove} />
    <RecipePicker t={t} language={language} />
  </>
}
