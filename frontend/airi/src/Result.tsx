import { useState } from 'react'
import { fruits, imageUrl, mockMode } from './api'
import type { Scene } from './api'

export function Counts({ scene }: { scene: Scene | null }) {
  return <dl className="counts">
    {fruits.map(fruit => <div key={fruit.key} className="count">
      <dt><span className="dot" style={{ background: fruit.color }} />{fruit.label}</dt>
      <dd>{scene && (mockMode || fruit.key !== 'pear') ? scene.counts[fruit.key] : '—'}</dd>
    </div>)}
  </dl>
}

export function SceneImage({ scene }: { scene: Scene }) {
  const [failed, setFailed] = useState(false)
  const { width, height, url } = scene.image
  const labelScale = (Math.max(width / 1.65, height) / 400)
  const labelHeight = 24 * labelScale

  if (failed) return <p className="error" role="alert">Не удалось загрузить фото сцены.</p>

  return <div className="scene-image">
    <img src={imageUrl(url)} alt="Фото выкладки фруктов" width={width} height={height} onError={() => setFailed(true)} />
    <svg viewBox={`0 0 ${width} ${height}`} aria-hidden="true">
      {scene.detections.map(detection => {
        const [x1, y1, x2, y2] = detection.bbox_xyxy
        const fruit = fruits[detection.class_id]
        const labelWidth = Math.min(140 * labelScale, width)
        const labelX = Math.min(x1, width - labelWidth)
        const labelY = Math.max(0, y1 - labelHeight)
        return <g key={detection.id}>
          <rect x={x1} y={y1} width={x2 - x1} height={y2 - y1}
            fill="none" stroke={fruit.color} strokeWidth="2" vectorEffect="non-scaling-stroke" />
          <rect x={labelX} y={labelY} width={labelWidth} height={labelHeight} rx={4 * labelScale} fill={fruit.color} />
          <text x={labelX + 6 * labelScale} y={labelY + 16 * labelScale} fontSize={13 * labelScale} fill="#101712">
            {fruit.singular} {Math.round(detection.confidence * 100)}%
          </text>
        </g>
      })}
    </svg>
    <ul className="sr-only" aria-label="Обнаруженные фрукты">
      {scene.detections.map(item => <li key={item.id}>
        {fruits[item.class_id].singular} {Math.round(item.confidence * 100)}%
      </li>)}
    </ul>
  </div>
}
