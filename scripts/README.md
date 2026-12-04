# Команды для модели

Команды выполняются из корня репозитория после `uv sync --frozen`. Подготовленные фотографии, локальные веса и логи лежат в `var/`.

- `uv run python -m scripts.fetch_model` скачивает выбранные веса из релиза и проверяет SHA-256 перед заменой локального файла.
- `uv run python -m scripts.predict_batch INPUT var/predictions.json` использует те же веса, EXIF-поворот и конфигурацию, что API. Параметр `INPUT` — папка с JPEG и PNG.
- `uv run python -m scripts.train_detector --data DATA.yaml --weights INITIAL.pt --out var/runs/NAME --epochs 8 --device mps` обучает локальные веса. Для запуска без Apple GPU используйте `--device cpu`.
- `uv run python -m scripts.evaluate_detector --dataset DATA --weights CANDIDATE.pt --split val --confidence 0.4 --out var/evaluation/NAME.json` оценивает разметку YOLO. Для плоского набора `images/` и `labels/` добавьте `--flat`. С порогом 0.4 на тесте используйте `--split test`; подбор порога разрешён на отдельной проверочной части.
- `uv run python -m scripts.data.prepare_field_holdout` восстанавливает проверку на восьми реальных фото с исправленной разметкой. Параметр `--out` задаёт новую выходную папку.
- `uv run python -m scripts.appearance_external_eval` проверяет эксперимент с видимым состоянием после выполнения `appearance_transfer` и `appearance_external_fetch`. Результат пишется в `var/datasets/appearance-external/evaluation/`.

В [отчёте модели](../MODEL_REPORT.md) приведены источники наборов, параметры обучения, метрики и происхождение результатов.
