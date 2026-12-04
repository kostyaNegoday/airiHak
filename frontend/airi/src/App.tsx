import { useLayoutEffect, useState } from 'react'
import History from './History'
import Scan from './Scan'
import Settings from './Settings'
import { mockMode } from './api'
import { applyPreferences, readPreferences, savePreferences, translate } from './preferences'
import type { Translate } from './preferences'
import './App.css'

const pages = [
  { id: 'scan', label: 'Проверка', title: 'Проверка выкладки' },
  { id: 'history', label: 'История', title: 'История сцен' },
  { id: 'settings', label: 'Настройки', title: 'Настройки' },
] as const

export default function App() {
  const [page, setPage] = useState<(typeof pages)[number]['id']>('scan')
  const [cameraOpen, setCameraOpen] = useState(false)
  const [preferences, setPreferences] = useState(readPreferences)
  const { language } = preferences
  const t: Translate = message => translate(language, message)

  useLayoutEffect(() => {
    applyPreferences(preferences)
    savePreferences(preferences)
  }, [preferences])

  useLayoutEffect(() => {
    const active = pages.find(item => item.id === page) ?? pages[0]
    document.title = 'AIRI · ' + translate(language, active.title)
  }, [language, page])

  return <>
    <header className="topbar">
      <div className="topbar-inner">
        <a className="brand" href="./" aria-label={t('AIRI, главная')}>
          <span className="brand-icon" aria-hidden="true">⌗</span>AIRI
        </a>
        <nav aria-label={t('Основное меню')}>
          {pages.map(item => <button key={item.id} aria-current={page === item.id ? 'page' : undefined}
            onClick={() => { if (item.id !== 'scan') setCameraOpen(false); setPage(item.id) }}>{t(item.label)}</button>)}
        </nav>
      </div>
    </header>
    <main>
      {mockMode && <p className="mock-notice">{t('Тестовый режим · рамки и счётчики заданы заранее')}</p>}
      <div hidden={page !== 'scan'}><Scan t={t} language={language} cameraOpen={cameraOpen} setCameraOpen={setCameraOpen} /></div>
      {page === 'history' && <History t={t} language={language} />}
      {page === 'settings' && <Settings preferences={preferences} update={setPreferences} t={t} />}
    </main>
  </>
}
