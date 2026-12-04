import { useState } from 'react'
import History from './History'
import Scan from './Scan'
import { mockMode } from './api'
import './App.css'

export default function App() {
  const [page, setPage] = useState<'scan' | 'history'>('scan')

  return <>
    <header className="topbar">
      <div className="topbar-inner">
        <a className="brand" href="./" aria-label="AIRI, главная">
          <span className="brand-icon" aria-hidden="true">⌗</span>AIRI
        </a>
        <nav aria-label="Основное меню">
          <button aria-current={page === 'scan' ? 'page' : undefined} onClick={() => setPage('scan')}>Проверка</button>
          <button disabled={!mockMode} aria-current={page === 'history' ? 'page' : undefined} onClick={() => setPage('history')}>История</button>
        </nav>
      </div>
    </header>
    <main>
      {mockMode && <p className="mock-notice">Тестовый режим · рамки и счётчики заданы заранее</p>}
      <div hidden={page !== 'scan'}><Scan /></div>
      {page === 'history' && <History />}
    </main>
  </>
}
