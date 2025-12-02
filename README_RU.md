# Affiliate Analytics Assistant (AAA) — Alpha Build (MVP)

MVP на Streamlit для аффилиейт- и маркетинговой аналитики: офлайн-демо на тестовых данных, модульный ETL (ingest → enrich → analyze → visualize → export), инсайты и рекомендации в пару кликов.

---

## Что уже есть

- **Единая схема + адаптивные алиасы**  
  CSV/Parquet с произвольными названиями колонок автоматически приводятся к v1-схеме (`date, source, campaign, adset, creative_id, geo, device, impressions, clicks, spend, conversions, revenue`). Числовые поля чистятся от разделителей тысяч/пробелов, запятых и приводятся к числам.
- **Дашборды (Streamlit)**  
  `Overview`, `Forecast`, `Insights (топ-движения + мини-рекомендации)`, `Data quality`, `Anomalies (EWMA/Z-score)`, `Budget Advisor`.
- **Офлайн-демо**  
  Работает полностью офлайн на тестовом паке, без внешних API.
- **Экспорты**  
  CSV / JSONL для всех ключевых модулей; в Forecast также XLSX (через openpyxl/xlsxwriter).
- **Логи и снапшоты**  
  В `logs/` сохраняются runtime-логи; snapshot-скрипт позволяет фиксировать сборки и воспроизводить.
- **UX “3 клика до инсайта”**  
  Выбираем период → фильтр (GEO/источник/кампания/креатив) → получаем инсайты + рекомендации.

---

## Структура репозитория (top level)

```
app/                # Streamlit UI (ui_main + pages/*)
core/               # утилиты/аналитика, используемые страницами
data/               # тестовые и обработанные данные (cache, CSV/Parquet)
exports/            # папка для экспортов
launchers/          # запускаторы (Windows / Linux)
logs/               # runtime-логи
qa/                 # smoke-тесты, проверки
scripts/            # snapshot и packaging-скрипты
build/, tools/, etc # упаковка и служебные
```

---

## Требования

- Python **3.10+** (совместим с 3.11).  
- Основные зависимости — в `requirements.txt` (Streamlit, pandas, pyarrow, openpyxl/xlsxwriter, Altair и др.).  
- Для разработки/CI — `requirements-dev.txt` (pytest/black/flake8).  
- Для QA/демо — `requirements-qa.txt` (requests, plotly, Streamlit, PyYAML и др.).

> Совет: для запуска MVP достаточно `requirements.txt`. Для CI — добавить `-r requirements-dev.txt`. Для QA — добавить `-r requirements-qa.txt`.

---

## Быстрый старт

### Windows

1. **Установить зависимости**  
   Запустить `launchers\install_deps.bat`.  
   Скрипт:
   - создаст виртуальное окружение `.venv\` (если его нет),
   - обновит `pip`,
   - поставит пакеты из `requirements.txt` (+ при наличии `requirements-qa.txt` / `requirements-dev.txt`).

2. **Запуск приложения**  
   Запустить `launchers\run_windows.bat` и выбрать:
   - **[1] Cold run** — очистка кэша → snapshot → запуск Streamlit  
   - **[2] Warm run** — snapshot → запуск Streamlit  

   Логи пишутся в `logs\`.

### Linux

```bash
cd launchers
chmod +x run_linux.sh install_deps_linux.sh
./install_deps_linux.sh     # установка зависимостей
./run_linux.sh              # меню [1] Cold / [2] Warm
```

---

## Загрузка своих данных

- Загружайте CSV/Parquet на любой странице с аплоадером (обычно на **Overview**).  
- Алиасы подхватят разные варианты названий: `amount_spent → spend`, `turnover → revenue`, `campaign_name → campaign`, `country_code → geo` и др.  
- Числовая очистка убирает пробелы, неразрывные пробелы, разделители тысяч и конвертирует запятую в точку.

Если отсутствует ключевое поле (например, **date**) — UI покажет подсказку с ожиданиями.

---

## Экспорты

- **CSV** — для всех таблиц/отчётов.  
- **Forecast**: CSV, JSONL (даты в ISO UTC), XLSX (требует openpyxl/xlsxwriter — входят в requirements).

---

## QA / Health

- **Smoke-тест**:
  ```bash
  python scripts/qa/smoke_test.py
  ```
  Печатает JSON-резюме по данным (строки/колонки, наличие spend/revenue и т.п.).

- В приложении есть страница **Tests & Health** для runtime-проверок.

---

## Упаковка

- **Сборка архива**:
  ```bash
  python build/package.py
  ```
  В `dist/` появится ZIP с приложением, данными и launchers.

---

## Траблшутинг

**Белый экран при старте**  
- Обычно это ранний `st.stop()` или пустой render. Мы добавили заставку и редирект на Overview.  
- Обновите вкладку (Ctrl+F5) или выберите Overview в меню.

**Ошибка “No module named streamlit/plotly”**  
- Повторно запустите `install_deps.bat` (Windows) или `install_deps_linux.sh` (Linux).  
- Либо вручную:
  ```bash
  python -m pip install -r requirements.txt
  python -m pip install -r requirements-qa.txt   # при необходимости
  ```

**Порт 8501 занят**  
- Закройте другие инстансы или запускайте:
  ```bash
  streamlit run app/ui_main.py --server.port 8502
  ```

**Ошибка при создании venv (Windows)**  
- Поставьте Python 3.10+ с python.org и добавьте его в PATH.  
- За корпоративным прокси настройте `PIP_INDEX_URL` и `PIP_TRUSTED_HOST`.

---

## Режим и логи

- `AAA_RUN_MODE=alpha` (по умолчанию) отображается в UI.  
- Логи: `logs/run_launch.txt`, `logs/run_warm.txt`, `logs/run_cold.txt` + консоль Streamlit.

---

## Roadmap (после Alpha)

- Стабилизация контракта модулей, атрибуция v2, NLP по креативам, анти-фрод.  
- Экспорт действий (в рекламные кабинеты) в режиме Prod.  
- Новые коннекторы (Meta/GA4) с офлайн-фолбэками.

---

## Лицензия

Внутренний прототип (Alpha). Все права защищены владельцами проекта.
