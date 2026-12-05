# Детектор фруктов

Классы детектора: `0 apple`, `1 banana`, `2 pear`, `3 orange`. Счётчики относятся только к целым видимым фруктам. Очищенные апельсины, срезы и муляжи входят в отрицательные примеры, но сама модель не выдаёт отдельный класс «муляж» или «в разрезе».

## Данные

| Источник | Роль |
| --- | --- |
| [Fruit Images for Object Detection](https://www.kaggle.com/datasets/mbkinaci/fruit-images-for-object-detection), v1, CC0 по метаданным Kaggle | 240 обучающих и 60 проверочных реальных кадров. Apple, banana, orange. Преобразование VOC → YOLO. |
| [Fruits-360 original-size](https://github.com/fruits-360/fruits-360-original-size), Mihai Oltean, CC BY-SA 4.0 | Выбранные группы одного экземпляра, сегментация белого фона и композиции. Соседние кадры и варианты поворота одного экземпляра остаются в одном разделе. |
| [COCO128](https://docs.ultralytics.com/datasets/detect/coco128/) | Фоны для части композиций, с фильтром целевых классов по доступной разметке. Эти композиции не считаются независимыми реальными снимками. |
| [Pear640](https://github.com/ai-agriculture-circuits-and-systems/Pear640), CC BY 4.0 по описанию авторов | Реальные груши в саду. Плитки одной исходной фотографии удерживаются в одной части. |
| Wikimedia Commons | Отдельные вручную проверенные сложные отрицательные кадры и независимая полевая проверка; авторы и лицензии указаны в манифестах. Эти части не пересекаются. |

Синтетические композиции и публичные изображения не являются собственной съёмкой. Для хакатонной сдачи нужно приложить подтверждение согласованного исключения или отдельно собрать собственную выборку по требованиям организаторов. [Команда аудита проверяет квоты и разделение реальных фотографий](own-dataset.md). Организаторский набор не используется для подготовки данных или настройки модели.

## Воспроизведение

Из корня проекта после установки зависимостей и скачивания стартового `yolo11n.pt`:

```sh
mkdir -p var/datasets/case_fruit_kaggle/raw var/datasets/pear640
curl -fL 'https://www.kaggle.com/api/v1/datasets/download/mbkinaci/fruit-images-for-object-detection?datasetVersionNumber=1' -o var/datasets/case_fruit_kaggle/raw/fruit-images-for-object-detection.zip
python -m scripts.data.convert_case_fruit_kaggle var/datasets/case_fruit_kaggle/raw/fruit-images-for-object-detection.zip var/datasets/case_fruit_kaggle/yolo
python -m scripts.fetch_fruits360 --per-group 10 --revision d08d3d5b1abfdace697870b0f6aeee0a4edb74b4
curl -fL https://github.com/ultralytics/assets/releases/download/v0.0.0/coco128.zip -o var/datasets/coco128.zip
python -m scripts.prepare_fruits360 --case var/datasets/case_fruit_kaggle/yolo --out var/datasets/fruit-mixed-v1
python -m scripts.train_detector --data var/datasets/case_fruit_kaggle/yolo/data.yaml --out var/runs/case-v1 --epochs 5 --device mps
python -m scripts.train_detector --data var/datasets/fruit-mixed-v1/data.yaml --weights var/runs/case-v1/weights/best.pt --out var/runs/mixed-v1 --epochs 14 --device mps
curl -fL https://api.kaggle.com/v1/datasets/download/projectlzp201910094/pear640 -o var/datasets/pear640/pear640.zip
python -m scripts.data.add_pear640 --archive var/datasets/pear640/pear640.zip --base var/datasets/fruit-mixed-v1 --out var/datasets/fruit-mixed-v2 --holdout var/datasets/pear640/holdout
python -m scripts.train_detector --data var/datasets/fruit-mixed-v2/data.yaml --weights var/runs/mixed-v1/weights/best.pt --out var/runs/mixed-v2 --epochs 8 --image-size 512 --device mps
python -m scripts.data.add_hard_negatives --base var/datasets/fruit-mixed-v1 --orchard var/datasets/fruit-mixed-v2 --download var/datasets/hard-negatives --out var/datasets/fruit-mixed-v3
python -m scripts.train_detector --data var/datasets/fruit-mixed-v3/data.yaml --weights var/runs/mixed-v1/weights/best.pt --out var/runs/mixed-v3 --epochs 6 --device mps --learning-rate 0.0002
python -m scripts.evaluate_detector --dataset var/datasets/fruit-mixed-v1 --weights var/artifacts/models/yolo11n.pt var/runs/mixed-v1/weights/best.pt --out var/evaluation/mixed.json --select-threshold
```

Команды запускают обучение на Apple Silicon с MPS. Для прогона без MPS задайте `--device cpu` или подходящий CUDA-индекс. Выбор порога выполняется только на val. В поле `macro_f1_over_present_classes` указано, сколько классов реально размечено на данном срезе. Метрика AP использует уверенности от 0,001, а F1 и MAE считают при отдельно указанном рабочем пороге. Сравнить результаты нужно на тех же изображениях и при той же геометрии входа.

## Пакетный прогон

```sh
uv run --locked python -m scripts.predict_batch /path/to/photos var/evaluation/batch.json
```

Команда проверяет SHA256 весов и конфига перед прогоном. Каждый JPEG/PNG получает отдельную запись, включая нулевые результаты и ошибки чтения. При ошибках сохраняется отчёт и команда завершается с ненулевым кодом. Схема JSON внутренняя; при публикации организаторами отдельного формата сдачи нужен адаптер.

## Эксперимент состояния

Подробная измеренная статистика и происхождение чисел — в [отчёте модели](../MODEL_REPORT.md). Экспериментальное распознавание свежести использует только отдельные сохранённые результаты и не меняет обязательные рамки или счётчики.

```sh
uv run --locked python -m scripts.appearance_fetch --per-folder 24 --workers 4
uv run --locked --with 'scikit-learn==1.8.0' --with joblib python -m scripts.appearance_experiment
uv run --locked python -m scripts.inspect_appearance photo.jpg var/artifacts/appearance/appearance-svc-parameters.json
```

Команда проверки читает переносимые параметры JSON без десериализации joblib. Сырой балл модели не является вероятностью. Груша, зрелость, разрез и материал в этом эксперименте возвращаются как неизвестные. Оценка по фото не определяет пригодность продукта к употреблению.
