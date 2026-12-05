# Infrastructure

Владелец: участник 2. Здесь будут конфигурации инфраструктуры. Корневой Compose будет запускать PostgreSQL с постоянным томом; backend на Apple Silicon может работать нативно для доступа к MPS.

Настройки описаны в [`.env.example`](../.env.example). Локальный `.env` и runtime-данные исключены из Git. Запуск PostgreSQL описан в [корневом README](../README.md).
