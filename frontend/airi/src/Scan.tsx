import { useRef, useState } from 'react'
import { api, errorMessage, mockMode } from './api'
import type { Scene } from './api'
import { Counts, SceneImage } from './Result'

const maxBytes = 15 * 1024 * 1024

export default function Scan() {
  const input = useRef<HTMLInputElement>(null)
  const busy = useRef(false)
  const [scene, setScene] = useState<Scene | null>(null)
  const [filename, setFilename] = useState('')
  const [phase, setPhase] = useState<'idle' | 'detecting' | 'saving'>('idle')
  const [error, setError] = useState('')
  const [dragging, setDragging] = useState(false)

  async function detect(file: File) {
    if (busy.current) return
    setScene(null)
    setFilename(file.name)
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
      setScene(await api.detect(file))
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
      <h1>Проверка выкладки</h1>
      <p>Загрузите фото, чтобы посчитать видимые фрукты.</p>
    </header>
    <div className="workspace">
      <section className="panel preview" aria-labelledby="photo-heading">
        <div className="panel-heading">
          <h2 id="photo-heading">Фото выкладки</h2>
          {scene && <button className="secondary" disabled={phase !== 'idle'} onClick={() => input.current?.click()}>Заменить фото</button>}
        </div>
        <input ref={input} hidden type="file" accept=".jpg,.jpeg,.png,image/jpeg,image/png" onChange={event => {
          const file = event.currentTarget.files?.[0]
          event.currentTarget.value = ''
          if (file) void detect(file)
        }} />
        {scene ? <SceneImage key={scene.id + scene.image.url} scene={scene} /> :
          <div className={`drop-zone ${dragging ? 'dragging' : ''}`}
            onDragOver={event => { event.preventDefault(); if (!busy.current) setDragging(true) }}
            onDragLeave={event => { if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setDragging(false) }}
            onDrop={event => {
              event.preventDefault()
              setDragging(false)
              const file = event.dataTransfer.files[0]
              if (file) void detect(file)
            }}>
            <span className="upload-icon" aria-hidden="true">＋</span>
            <strong>{phase === 'detecting' ? 'Обрабатываем фото…' : 'Перетащите фото сюда'}</strong>
            <p>JPEG или PNG · до 15 МиБ</p>
            <button className="primary" disabled={phase !== 'idle'} onClick={() => input.current?.click()}>Выбрать файл</button>
          </div>}
        {filename && <p className="filename">{filename}</p>}
      </section>
      <section className="panel result" aria-labelledby="result-heading" aria-busy={phase !== 'idle'}>
        <div className="panel-heading"><h2 id="result-heading">Результат</h2></div>
        <Counts scene={scene} />
        <p className="result-status" role="status">
          {phase === 'detecting' ? 'Распознавание в процессе' :
            scene?.status === 'saved' ? 'Сцена сохранена в истории' :
            scene ? (scene.detections.length ? `Всего обнаружено · ${scene.detections.length}` : 'Поддерживаемые фрукты не обнаружены') :
            'Здесь появятся результаты распознавания'}
        </p>
        {!mockMode && <p>YOLO11n распознаёт яблоки, бананы и апельсины. Груши и сохранение сцен появятся позже.</p>}
        <button className="primary" disabled={!mockMode || !scene || scene.status === 'saved' || phase !== 'idle'} onClick={() => void save()}>
          {phase === 'saving' ? 'Сохраняем…' : scene?.status === 'saved' ? 'Сохранено' : 'Сохранить сцену'}
        </button>
      </section>
    </div>
    {error && <p className="error" role="alert">{error}</p>}
  </>
}
