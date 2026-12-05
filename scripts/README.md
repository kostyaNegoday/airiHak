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
