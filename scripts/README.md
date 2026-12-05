# Команды для модели

Команды выполняются из корня репозитория после `uv sync --frozen`. Подготовленные фотографии, локальные веса и логи лежат в `var/`.

- `uv run python -m scripts.fetch_model` скачивает выбранные веса из релиза и проверяет SHA-256 перед заменой локального файла.
- `uv run python -m scripts.predict_batch INPUT var/predictions.json` использует те же веса, EXIF-поворот и конфигурацию, что API. Параметр `INPUT` — папка с JPEG и PNG.
- `uv run python -m scripts.train_detector --data DATA.yaml --weights INITIAL.pt --out var/runs/NAME --epochs 8 --device mps` обучает локальные веса. Для запуска без Apple GPU используйте `--device cpu`. Необязательный `--provenance var/runs/NAME-inputs.json` перед обучением сохраняет SHA-256 весов, изображений и разметки, число объектов и отрицательных кадров, версии ПО и проверяет точные совпадения между train/val. Укажите новый файл вне `--out`; поддерживаются плоские папки YOLO `images/...` с соответствующими `labels/...` и явными TXT для каждого изображения. Аудит не доказывает независимость похожих кадров или преобразованных копий.
- `uv run python -m scripts.evaluate_detector --dataset DATA --weights CANDIDATE.pt --split val --confidence 0.4 --out var/evaluation/NAME.json` оценивает разметку YOLO. Для плоского набора `images/` и `labels/` добавьте `--flat`. С порогом 0.4 на тесте используйте `--split test`; подбор порога разрешён на отдельной проверочной части.
- `uv run python -m scripts.data.prepare_field_holdout` восстанавливает проверку на восьми реальных фото с исправленной разметкой. Параметр `--out` задаёт новую выходную папку.
- `uv run python -m scripts.appearance_external_eval` проверяет эксперимент с видимым состоянием после выполнения `appearance_transfer` и `appearance_external_fetch`. Результат пишется в `var/datasets/appearance-external/evaluation/`.
- `uv run --with pyarrow==26.0.1 python -m scripts.appearance_banana_maturity` повторяет эксперимент по стадиям банана. Положите два Parquet из [отчёта](../ml/reports/banana-maturity-v1.json) в `var/datasets/banana-maturity/` под именами `bananaid.parquet` и `bananaimagebd-raw.parquet`.

В [отчёте модели](../MODEL_REPORT.md) приведены источники наборов, параметры обучения, метрики и происхождение результатов.

Внешняя проверка зрелости бананов Mendeley v2 (только объявленный test, около 199 MB по HTTP Range):

```bash
uv run python -m scripts.fetch_banana_mendeley_test
uv run --with pyarrow==26.0.1 python -m scripts.appearance_banana_mendeley_eval
```

Вторая команда использует сохранённый `var/datasets/banana-maturity/sapek-linear-ridge-head.npz` и `bananaid.parquet`, извлекает признаки на CPU и пишет `ml/reports/banana-maturity-mendeley-v2.json`. Сначала выполните существующий эксперимент Sapek для получения головы. Источники train/val Mendeley не скачиваются: межчастевую независимость этих данных такая проверка не подтверждает. Параметр загрузчика `--out` меняет папку выгрузки; оценщик ожидает путь по умолчанию.

## Сбалансированный набор для повторного обучения

Команда `uv run --locked python -m scripts.prepare_balanced_replay` собирает `var/datasets/fruit-balanced-v10` из `fruit-domain-v9`. В train остаётся по одной садовой плитке из 12 разных исходных фото Pear640. Остальные обучающие примеры и val копируются побайтно. В `replay_recipe.json` записываются правило отбора, хеши и распределение классов.
