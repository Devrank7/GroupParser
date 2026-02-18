# GroupParser — AI-Powered Lead Generation System

Полностью автоматизированная система лидогенерации для Facebook и Telegram. 5 AI-агентов берут на себя 90% рутинной работы: находят группы, комментируют посты, публикуют контент, мониторят отклики и ведут DM-переписку до записи на звонок.

---

## Оглавление

1. [Быстрый старт за 15 минут](#быстрый-старт-за-15-минут)
2. [Архитектура системы](#архитектура-системы)
3. [Подготовка: что нужно до запуска](#подготовка-что-нужно-до-запуска)
4. [Агент 1: group-finder — Поиск групп](#агент-1-group-finder--поиск-групп)
5. [Агент 2: group-poster — Постинг в группы](#агент-2-group-poster--постинг-в-группы)
6. [Агент 3: fb-commenter — Комментирование постов](#агент-3-fb-commenter--комментирование-постов)
7. [Агент 4: content-scheduler — Контент-календарь на 14 дней](#агент-4-content-scheduler--контент-календарь-на-14-дней)
8. [Агент 5: fb-dm-responder — DM-воронка до звонка](#агент-5-fb-dm-responder--dm-воронка-до-звонка)
9. [Полный 14-дневный цикл кампании](#полный-14-дневный-цикл-кампании)
10. [Расписание на двоих (Hunter + Farmer)](#расписание-на-двоих-hunter--farmer)
11. [Настройка конфигов](#настройка-конфигов)
12. [Anti-Ban: правила безопасности](#anti-ban-правила-безопасности)
13. [Структура проекта](#структура-проекта)
14. [FAQ и устранение неполадок](#faq-и-устранение-неполадок)

---

## Быстрый старт за 15 минут

### Шаг 1: Установка зависимостей

```bash
# Установить зависимости каждого агента
pip install -r .agent/skills/group-finder/scripts/requirements.txt
pip install -r .agent/skills/group-poster/scripts/requirements.txt
pip install -r .agent/skills/fb-commenter/scripts/requirements.txt
pip install -r .agent/skills/fb-dm-responder/scripts/requirements.txt
pip install -r .agent/skills/content-scheduler/scripts/requirements.txt

# Установить антидетект-браузер Camoufox (для Facebook)
python -m camoufox fetch

# Установить Playwright (опционально, для discovery)
pip install playwright playwright-stealth && python -m playwright install chromium

# Создать директории для результатов
mkdir -p .agent/skills/group-finder/output
mkdir -p .agent/skills/group-poster/results
mkdir -p .agent/skills/fb-commenter/results
mkdir -p .agent/skills/fb-dm-responder/results
mkdir -p .agent/skills/content-scheduler/results
```

### Шаг 2: Получить API-ключи и куки

Вам понадобится минимум:

| Что | Зачем | Где взять |
|-----|-------|-----------|
| SerpAPI ключ | Google-поиск групп | [serpapi.com](https://serpapi.com) (100 бесплатных запросов/мес) |
| Facebook куки (`c_user` + `xs`) | Доступ к Facebook | DevTools → Application → Cookies → facebook.com |
| Telegram `api_id` + `api_hash` | Постинг через Telethon | [my.telegram.org](https://my.telegram.org) → API Development Tools |
| Резидентные прокси | Анти-бан (1 прокси = 1 аккаунт) | BrightData, SmartProxy, ProxyEmpire ($5-15/ГБ) |

### Шаг 3: Создать конфиги

```bash
# Для discovery
cp .agent/skills/group-finder/assets/config_template.json \
   .agent/skills/group-finder/config.json
# Заполните serpapi_key и facebook_cookies_path

# Для постинга
cp .agent/skills/group-poster/assets/config_template.json \
   .agent/skills/group-poster/config.json
# Заполните accounts (куки + прокси для каждого FB-аккаунта)

# Для комментирования
cp .agent/skills/fb-commenter/assets/config_template.json \
   .agent/skills/fb-commenter/config.json

# Для DM-воронки
cp .agent/skills/fb-dm-responder/assets/config_template.json \
   .agent/skills/fb-dm-responder/config.json
```

### Шаг 4: Запустить первую кампанию

Попросите AI-агента Claude:

> **"Найди группы стоматологов в Дубае и начни 14-дневную кампанию"**

Или на английском:

> **"Find dentist groups in Dubai and start a 14-day campaign"**

Агент сам выполнит: discovery → scoring → calendar → commenting → posting → DM.

---

## Архитектура системы

```
┌─────────────────────────────────────────────────────────────┐
│                     AI Agent (Claude)                        │
│              Читает CLAUDE.md → знает все скиллы             │
├──────────┬──────────┬───────────┬────────────┬──────────────┤
│  group-  │  group-  │    fb-    │  content-  │  fb-dm-      │
│  finder  │  poster  │ commenter │ scheduler  │  responder   │
│          │          │           │            │              │
│ Discovery│ Posting  │ Commenting│  Calendar  │  DM Funnel   │
│ Google   │ Facebook │ AI comments│ 14 days   │  Monitor     │
│ Facebook │ Telegram │ 5 categories│ 6 types  │  DM Step 1-3 │
│ Telegram │ (Telethon)│ 12/day   │ Auto-gen   │  Demo Queue  │
└──────┬───┴─────┬────┴─────┬─────┴──────┬─────┴───────┬──────┘
       │         │          │            │             │
       └─────────┴──────────┴────────────┴─────────────┘
                            │
                    .agent/shared/
              ┌──────────────────────────┐
              │ human_simulator.py       │  Bezier мышь, человеческий набор
              │ browser_manager.py       │  Camoufox lifecycle
              │ account_manager.py       │  Ротация аккаунтов (LRU)
              │ base_state.py            │  Crash-safe JSON persistence
              └──────────────────────────┘
```

**Ключевые принципы:**
- Каждый агент = отдельная директория в `.agent/skills/`
- Общий код вынесен в `.agent/shared/` (не дублируется)
- Все состояния сохраняются в JSON (atomic write: tmp + rename = crash-safe)
- Флаг `--resume` для любого прерванного процесса
- Флаг `--dry-run` для тестирования без реальных действий

---

## Подготовка: что нужно до запуска

### Facebook: подготовка аккаунтов

Для каждого Facebook-аккаунта (рекомендуется 3-5 штук):

1. **Экспорт куков** — откройте Facebook в Chrome → DevTools (F12) → Application → Cookies → facebook.com. Скопируйте `c_user`, `xs`, `datr`, `fr` в JSON:

```json
[
  {"name": "c_user", "value": "YOUR_C_USER", "domain": ".facebook.com", "path": "/"},
  {"name": "xs", "value": "YOUR_XS", "domain": ".facebook.com", "path": "/"},
  {"name": "datr", "value": "YOUR_DATR", "domain": ".facebook.com", "path": "/"},
  {"name": "fr", "value": "YOUR_FR", "domain": ".facebook.com", "path": "/"}
]
```

Сохраните файл: `cookies/fb_main_1.json`

2. **Выделенный прокси** — каждый аккаунт должен использовать свой резидентный или мобильный прокси. Формат: `socks5://user:pass@ip:port`

3. **Прогрев аккаунтов** — новые аккаунты нужно прогреть 2-4 недели перед использованием. Система отслеживает уровень прогрева: `new` → `warmed` → `aged` → `trusted`.

### Telegram: подготовка

1. **Получите API credentials** — зайдите на [my.telegram.org](https://my.telegram.org), создайте приложение, получите `api_id` и `api_hash`

2. **Создайте .session файл** — запустите интерактивный логин один раз:

```python
from telethon import TelegramClient
client = TelegramClient("my_session", api_id=12345, api_hash="your_hash")
client.start()  # Введёт код подтверждения
```

После этого появится файл `my_session.session` — это ваша авторизация.

---

## Агент 1: group-finder — Поиск групп

### Что делает
Находит Facebook-группы и Telegram-каналы/чаты по нише и локации через Google Dorking, прямой скрейпинг Facebook и Telegram API.

### Как использовать через AI-агента

Скажите:
> "Найди группы стоматологов в Москве"
> "Find real estate agent groups in Dubai"
> "Поиск групп по HVAC в США"

### Как использовать вручную

```bash
# 1. Поиск групп
python .agent/skills/group-finder/scripts/run_discovery.py \
  --niche "dentist" \
  --location "Dubai, UAE" \
  --platforms facebook,telegram \
  --output results \
  --output-dir .agent/skills/group-finder/output \
  --deep

# 2. Оценка живости (ОБЯЗАТЕЛЬНО после поиска)
python .agent/skills/group-finder/scripts/liveness_scorer.py \
  --input .agent/skills/group-finder/output/results.json \
  --output .agent/skills/group-finder/output/scored_groups.json \
  --min-score 40
```

### Что получите на выходе

Файл `scored_groups.json` — массив групп с оценками:

```json
[
  {
    "platform": "facebook",
    "name": "Dubai Dentists Network",
    "url": "https://www.facebook.com/groups/dubaidentists",
    "members": 8500,
    "privacy": "public",
    "liveness_score": 78.3,
    "avg_comments_per_post": 4.2,
    "posts_last_week": 12
  }
]
```

**Liveness Score** (0-100):
- 🟢 70+ — живая активная группа, идеально для работы
- 🟡 40-70 — средняя активность, можно использовать
- 🔴 < 40 — мёртвая группа, пропускаем

### Конфиг группы-finder

Файл: `.agent/skills/group-finder/config.json`

```json
{
  "serpapi_key": "ваш_ключ_serpapi",
  "facebook_cookies_path": "cookies.json",
  "facebook_headless": true,
  "rate_limits": {
    "facebook_delay_min": 5.0,
    "facebook_delay_max": 12.0,
    "google_delay_min": 2.0,
    "google_delay_max": 5.0
  }
}
```

---

## Агент 2: group-poster — Постинг в группы

### Что делает
Публикует AI-сгенерированные рекламные посты в Facebook-группы (через антидетект-браузер Camoufox) и Telegram-группы (через Telethon API).

### Как использовать через AI-агента

> "Запости рекламу в найденные группы"
> "Post ads to scored groups on Facebook"
> "Разошли рекламу в Telegram группы"

### Как использовать вручную

```bash
# Facebook (через Camoufox браузер)
python .agent/skills/group-poster/scripts/run_poster.py \
  --groups .agent/skills/group-poster/data/facebook.groups.json \
  --ad .agent/skills/group-poster/data/ad.md \
  --platform facebook \
  --config config.json

# Telegram (через Telethon API, без браузера)
python .agent/skills/group-poster/scripts/run_poster.py \
  --groups telegram_groups.json \
  --ad .agent/skills/group-poster/data/ad.md \
  --platform telegram \
  --config config.json

# Тестовый прогон (без реальной публикации)
python .agent/skills/group-poster/scripts/run_poster.py \
  --groups groups.json \
  --ad .agent/skills/group-poster/data/ad.md \
  --platform facebook \
  --config config.json \
  --dry-run

# Продолжить прерванную кампанию
python .agent/skills/group-poster/scripts/run_poster.py \
  --groups groups.json \
  --ad .agent/skills/group-poster/data/ad.md \
  --platform facebook \
  --config config.json \
  --resume
```

### Как работает контент-спиннер

AI автоматически:
1. **Определяет индустрию** группы по названию и описанию (dental, real_estate, legal, hvac, salon и ещё 10 индустрий)
2. **Выбирает шаблон** из 5 pain-point шаблонов (lost leads, DM overload, missed calls, scale without hiring, competitor already has this)
3. **Генерирует уникальный текст** — каждый пост уникален (< 30% n-gram пересечение с предыдущими)
4. **Адаптирует под группу** — подставляет индустрию, релевантные примеры, статистику

### Два режима работы

| Режим | Посты/день | Аккаунты | Задержка между постами | Для кого |
|-------|-----------|----------|----------------------|----------|
| `safe` | 15-20 | 1 аккаунт | 5-10 мин | Новые/ценные аккаунты |
| `aggressive` | 100+ | 3-5 аккаунтов | 3-6 мин | Прогретые aged аккаунты |

---

## Агент 3: fb-commenter — Комментирование постов

### Что делает
Сканирует ленту целевых Facebook-групп, находит релевантные посты и оставляет AI-сгенерированные комментарии, которые выглядят как естественный ответ от коллеги по бизнесу.

### Зачем это нужно
Комментарии строят доверие. Дни 1-2 каждой кампании — только комментирование, без постинга. Это снижает риск бана и создаёт историю активности в группе.

### Как использовать через AI-агента

> "Начни комментировать в целевых группах"
> "Комментируй посты в группах стоматологов"
> "Start commenting in target groups"

### Как использовать вручную

```bash
python .agent/skills/fb-commenter/scripts/run_commenter.py \
  --groups .agent/skills/fb-commenter/data/target_groups.json \
  --templates .agent/skills/fb-commenter/assets/comment_templates.md \
  --config config.json

# Тестовый прогон
python .agent/skills/fb-commenter/scripts/run_commenter.py \
  --groups target_groups.json \
  --templates assets/comment_templates.md \
  --config config.json \
  --dry-run
```

### 5 категорий постов для комментирования

| Категория | Что ищем | Пример поста | Пример комментария |
|-----------|---------|-------------|-------------------|
| `lack_of_clients` | Жалобы на нехватку клиентов | "Calendar is empty this week..." | "We found 78% of visitors leave without contact. Auto-response tripled conversion. Happy to share." |
| `marketing_questions` | Вопросы про маркетинг | "Which ads work best?" | "Main issue isn't traffic, it's conversion. 90% lose leads at first contact..." |
| `ai_automation` | Обсуждение AI-инструментов | "Anyone using AI for business?" | "Fastest AI win: automating first contact. One client got +23 leads in 3 weeks..." |
| `chatbot_questions` | Вопросы про чатботы | "Is a chatbot worth it?" | "Old button bots are outdated. AI bots increased chat conversion from 8% to 23%..." |
| `business_problems` | Выгорание, перегрузка | "I'm doing everything myself..." | "Automate first customer contact — frees up 2-3 hours daily..." |

### Лимиты безопасности

- Максимум **12 комментариев/день** на аккаунт
- **15-30 минут** между комментариями (рандомизированная Гауссова задержка)
- Паттерн батчей: 3-4 комментария → 30-60 мин отдых
- Прогрев сессии: 2-5 мин скроллинг ленты перед первым комментарием
- Ночной режим: нет комментариев 23:00-07:00

---

## Агент 4: content-scheduler — Контент-календарь на 14 дней

### Что делает
Генерирует полный 14-дневный контент-план с автоматической генерацией текстов для каждого типа поста.

### Как использовать через AI-агента

> "Создай контент-календарь на 14 дней"
> "Generate a 14-day content calendar"
> "Контент-план для групп стоматологов"

### Как использовать вручную

```bash
# Сгенерировать календарь
python .agent/skills/content-scheduler/scripts/run_scheduler.py \
  --groups scored_groups.json \
  --generate-calendar \
  --output-dir .agent/skills/content-scheduler/results

# Посмотреть план на конкретный день
python .agent/skills/content-scheduler/scripts/run_scheduler.py \
  --groups scored_groups.json \
  --day 5 \
  --output-dir .agent/skills/content-scheduler/results

# Тестовый прогон
python .agent/skills/content-scheduler/scripts/run_scheduler.py \
  --groups scored_groups.json \
  --generate-calendar \
  --dry-run \
  --output-dir .agent/skills/content-scheduler/results
```

### Шаблон календаря

| День | Тип контента | Что делаем | Слов |
|------|-------------|-----------|------|
| 1-2 | `COMMENT_ONLY` | Только комментируем (fb-commenter). Строим доверие, вступаем в диалоги. | — |
| 3-4 | `provocative_question` | Провокационные вопросы: "Кто считал сколько заявок теряется после 18:00?" | 100 |
| 3-4 | `mini_case` | Мини-кейсы: "Сгенерировал AI-ассистента за 30 секунд. Результат..." | 150 |
| 5-6 | `video_post` | Текст к видео-записи экрана: "30 секунд. Столько нужно чтобы..." | 80 |
| 7-8 | `statistics` | Подборка статистики: "5 фактов которые должен знать каждый стоматолог" | 120 |
| 7-8 | `poll` | Опросы: "Как быстро вы отвечаете на заявки с сайта?" | 60 |
| 9-14 | `social_proof` | Результаты: "Обновление по эксперименту с AI-ассистентом..." | 120 |

### Автодетекция индустрии

Система автоматически определяет индустрию группы по ключевым словам и адаптирует контент. Поддерживается 15 индустрий: dental, real_estate, legal, hvac, salon, restaurant, medical, fitness, automotive, agency, coaching, ecommerce, construction, insurance, accounting.

---

## Агент 5: fb-dm-responder — DM-воронка до звонка

### Что делает
Мониторит комментарии-триггеры на наших постах, инициирует DM-переписку и ведёт лида по воронке до записи на звонок.

### Как использовать через AI-агента

> "Проверь триггеры на постах"
> "Отправь DM новым лидам"
> "Покажи pipeline"
> "Проверь очередь демо"

### 7 команд CLI

```bash
# 1. Мониторинг триггеров на постах
python .agent/skills/fb-dm-responder/scripts/run_dm_responder.py monitor \
  --posts .agent/skills/fb-dm-responder/data/monitored_posts.json \
  --config config.json

# 2. Отправить DM Step 1 (приветствие + запрос URL)
python .agent/skills/fb-dm-responder/scripts/run_dm_responder.py respond \
  --config config.json

# 3. Проверить ответы с URL в переписке
python .agent/skills/fb-dm-responder/scripts/run_dm_responder.py check-urls \
  --config config.json

# 4. Отправить демо-ссылки (после ручной генерации виджета)
python .agent/skills/fb-dm-responder/scripts/run_dm_responder.py send-demos \
  --config config.json

# 5. Follow-up лидам без ответа (через 24 часа)
python .agent/skills/fb-dm-responder/scripts/run_dm_responder.py follow-up \
  --config config.json

# 6. Статистика pipeline (лиды по стадиям)
python .agent/skills/fb-dm-responder/scripts/run_dm_responder.py pipeline

# 7. Очередь демо (кому нужно сгенерировать виджет)
python .agent/skills/fb-dm-responder/scripts/run_dm_responder.py queue
```

### Воронка DM (8 стадий)

```
Комментарий "хочу"/"interested" на нашем посте
                    │
                    ▼
              ┌─ DETECTED ──────────────────────────────────┐
              │  Новый лид обнаружен                         │
              └──────────────┬──────────────────────────────┘
                             │  respond (DM Step 1)
                             ▼
              ┌─ DM_STEP1 ──────────────────────────────────┐
              │  "Привет! Скинь ссылку на сайт — покажу      │
              │   AI-виджет за 30 сек. Бесплатно."           │
              └──────────────┬──────────────────────────────┘
                             │  check-urls
                             ▼
              ┌─ URL_RECEIVED ──────────────────────────────┐
              │  Лид прислал URL своего сайта                │
              └──────────────┬──────────────────────────────┘
                             │  (автоматически)
                             ▼
              ┌─ AWAITING_DEMO ─────────────────────────────┐
              │  ⚠️ РУЧНОЙ ШАГ: сгенерировать виджет         │
              │  Запустите queue → создайте демо → set_demo_url│
              └──────────────┬──────────────────────────────┘
                             │  send-demos (DM Step 2)
                             ▼
              ┌─ DM_STEP2 ──────────────────────────────────┐
              │  "Готово! Вот твой AI-виджет: {url}           │
              │   Попробуй задать вопросы про бизнес."       │
              └──────────────┬──────────────────────────────┘
                             │  (ручная отметка)
                             ▼
              ┌─ POSITIVE ──────────────────────────────────┐
              │  Лид положительно отреагировал               │
              └──────────────┬──────────────────────────────┘
                             │  DM Step 3
                             ▼
              ┌─ DM_STEP3 ──────────────────────────────────┐
              │  "Давай созвонимся на 15 мин —               │
              │   покажу интеграцию. Когда удобно?"          │
              └──────────────┬──────────────────────────────┘
                             │  (лид назначает время)
                             ▼
              ┌─ CALL_BOOKED ───────────────────────────────┐
              │  ✅ Звонок записан. Передаём в продажи.       │
              └─────────────────────────────────────────────┘
```

### Триггер-слова (настраиваемые)

| Язык | Слова |
|------|-------|
| Русский | хочу, результат, интересно, покажи, расскажи, как |
| Английский | want, interested, show me, how, tell me, demo |

### Автоопределение языка

Система проверяет наличие кириллицы в комментарии и имени автора. Если есть кириллица — отвечает на русском, иначе на английском.

### Follow-up стратегия

- Если лид не ответил через **24 часа** — отправляем мягкое напоминание
- Максимум **1 follow-up** на лида
- Максимум **3 follow-up** в день

---

## Полный 14-дневный цикл кампании

Вот как выглядит полная кампания от начала до конца:

### Фаза 0: Подготовка (1 день)

```
Вы → AI-агенту: "Найди группы стоматологов в Дубае"
```

AI-агент выполняет:
1. `group-finder` → находит 50-100 групп через Google + Facebook + Telegram
2. `liveness_scorer` → фильтрует мёртвые группы, оставляет живые (score 50+)
3. Показывает вам топ-10 групп с оценками
4. Спрашивает: "Начинаем кампанию?"

### Фаза 1: Комментирование (Дни 1-2)

```
Вы → AI-агенту: "Начни комментировать"
```

AI-агент выполняет:
1. `fb-commenter` → сканирует ленту каждой группы
2. Находит посты в 5 целевых категориях
3. Генерирует уникальные комментарии через LLM
4. Публикует 10-12 комментариев/день с задержками 15-30 мин
5. Сохраняет состояние для resume

**Цель:** Создать историю активности, начать строить доверие.

### Фаза 2: Активный контент (Дни 3-8)

```
Вы → AI-агенту: "Начни постить по календарю"
```

AI-агент выполняет:
1. `content-scheduler` → генерирует контент по шаблону дня
2. `group-poster` → публикует посты в Facebook-группы (Camoufox)
3. `group-poster` → публикует в Telegram-группы (Telethon)
4. Продолжает `fb-commenter` параллельно
5. `fb-dm-responder monitor` → мониторит комментарии-триггеры

| День | Тип контента | Примерный контент |
|------|-------------|-------------------|
| 3 | Провокационный вопрос | "Кто считал сколько заявок теряется после 18:00?" |
| 4 | Мини-кейс | "Сгенерировал AI-ассистента за 30 сек для клиники..." |
| 5 | Видео-пост | "30 секунд. Столько нужно для создания AI-виджета." |
| 6 | Видео-пост | Второе видео с другой индустрией |
| 7 | Статистика | "5 фактов: 78% клиентов ожидают ответ за 5 минут..." |
| 8 | Опрос | "Как быстро вы отвечаете на заявки с сайта?" |

### Фаза 3: Обработка лидов (Дни 3-14, параллельно)

```
Вы → AI-агенту: "Проверь триггеры и отправь DM"
```

AI-агент выполняет:
1. `fb-dm-responder monitor` → находит новые комментарии "хочу", "interested"
2. `fb-dm-responder respond` → отправляет DM Step 1 (просит URL сайта)
3. `fb-dm-responder check-urls` → проверяет ответы с URL
4. **Вы** генерируете AI-виджет вручную (30 секунд на виджет)
5. `fb-dm-responder send-demos` → отправляет демо-ссылку
6. `fb-dm-responder follow-up` → напоминает через 24 часа
7. `fb-dm-responder pipeline` → показывает статистику воронки

### Фаза 4: Масштабирование (Дни 9-14)

```
Вы → AI-агенту: "Добавь социальное доказательство, масштабируй"
```

AI-агент выполняет:
1. `content-scheduler` → генерирует `social_proof` посты с реальными результатами
2. `group-poster` → публикует в расширенный список групп
3. Продолжает DM-воронку
4. Вы записываете звонки с лидами из pipeline

---

## Расписание на двоих (Hunter + Farmer)

### Hunter — поиск и вовлечение

| Время | Действие | Инструмент |
|-------|---------|-----------|
| 09:00-09:30 | Проверить pipeline: `pipeline` | fb-dm-responder |
| 09:30-10:00 | Обработать новых лидов: `respond` | fb-dm-responder |
| 10:00-12:00 | Комментирование в группах | fb-commenter |
| 12:00-12:30 | Check URLs + follow-up | fb-dm-responder |
| 14:00-16:00 | Поиск новых групп (1 раз/неделю) | group-finder |
| 16:00-17:00 | Публикация контента по календарю | group-poster |

### Farmer — демо и продажи

| Время | Действие | Инструмент |
|-------|---------|-----------|
| 09:00-09:30 | Проверить очередь демо: `queue` | fb-dm-responder |
| 09:30-11:00 | Генерация виджетов для лидов | Вручную (30 сек/виджет) |
| 11:00-11:30 | Отправить демо: `send-demos` | fb-dm-responder |
| 11:30-12:00 | Проверить позитивные отклики → DM Step 3 | fb-dm-responder |
| 14:00-17:00 | Звонки с лидами (CALL_BOOKED) | Zoom/Google Meet |

---

## Настройка конфигов

### group-finder config

Файл: `.agent/skills/group-finder/config.json`

| Параметр | Описание | Пример |
|----------|---------|--------|
| `serpapi_key` | API-ключ SerpAPI для Google dorking | `"abc123..."` |
| `facebook_cookies_path` | Путь к файлу с куками Facebook | `"cookies.json"` |
| `facebook_headless` | Скрытый режим браузера | `true` |
| `rate_limits.facebook_delay_min/max` | Задержка между запросами к Facebook (сек) | `5.0` / `12.0` |
| `rate_limits.google_delay_min/max` | Задержка между Google запросами (сек) | `2.0` / `5.0` |

### group-poster config

Файл: `.agent/skills/group-poster/config.json`

| Параметр | Описание | Пример |
|----------|---------|--------|
| `active_mode` | Режим работы | `"safe"` или `"aggressive"` |
| `accounts[].cookies_path` | Путь к кукам аккаунта | `"cookies/fb_main_1.json"` |
| `accounts[].proxy` | SOCKS5 прокси | `"socks5://user:pass@ip:1080"` |
| `accounts[].warmup_level` | Уровень прогрева | `"new"`, `"warmed"`, `"aged"`, `"trusted"` |
| `accounts[].max_posts_per_day` | Лимит постов/день | `25` |
| `content_spinning.min_uniqueness_score` | Минимальная уникальность | `0.7` (70%) |
| `posting.night_mode.enabled` | Не постить ночью | `true` |

### fb-commenter config

Файл: `.agent/skills/fb-commenter/config.json`

| Параметр | Описание | Пример |
|----------|---------|--------|
| `rate_limits.max_comments_per_day` | Лимит комментариев/день | `12` |
| `rate_limits.comment_delay_min/max` | Задержка между комментариями (сек) | `900` / `1800` |
| `scanning.categories` | Категории постов для комментирования | `["lack_of_clients", ...]` |
| `content.max_length_words` | Макс. длина комментария (слов) | `80` |

### fb-dm-responder config

Файл: `.agent/skills/fb-dm-responder/config.json`

| Параметр | Описание | Пример |
|----------|---------|--------|
| `rate_limits.max_dms_per_day` | Лимит DM/день | `10` |
| `rate_limits.dm_delay_min/max` | Задержка между DM (сек) | `300` / `900` |
| `triggers.words_ru` | Русские триггер-слова | `["хочу", "интересно", ...]` |
| `triggers.words_en` | Английские триггер-слова | `["want", "interested", ...]` |
| `followup.delay_hours` | Через сколько часов follow-up | `24` |

---

## Anti-Ban: правила безопасности

### Facebook

| Правило | Значение |
|---------|---------|
| Максимум постов/день на аккаунт | 25 (aged) / 35 (trusted) |
| Задержка между постами | 3-10 мин (рандомизированная) |
| Максимум комментариев/день | 12 |
| Задержка между комментариями | 15-30 мин |
| Максимум DM/день | 10 |
| Ночной режим | 23:00-07:00 — без активности |
| Прогрев сессии | 2-5 мин скроллинг ленты перед действиями |
| Пауза батча | После 3-4 действий → 30-60 мин отдых |
| Пауза сессии | 4-8 часов между сессиями |
| 1 прокси = 1 аккаунт | Никогда не использовать общий прокси |

### Telegram (Telethon)

| Правило | Значение |
|---------|---------|
| Поиск групп/сессия | Максимум 30 |
| Задержка между поисками | 30-60 сек |
| Вступление в группы/день | Максимум 50 |
| Обработка FloodWaitError | Sleep 1.2x + рандомный jitter |
| Перерыв между сессиями | 2-4 часа |

### Антидетект-технологии

Все Facebook-операции идут через **Camoufox** — антидетект-браузер на базе Firefox:
- 0% detection rate (не определяется как бот)
- Рандомизированные fingerprints
- Bezier-кривые для движения мыши (имитация человека)
- Человеческий набор текста (50-150мс между символами)
- Рандомный скроллинг с переменной скоростью
- Навигация к случайным страницам между действиями

---

## Структура проекта

```
GroupParser/
├── CLAUDE.md                          # Инструкции для AI-агента
├── README.md                          # Этот файл
├── .agent/
│   ├── shared/                        # Общие утилиты
│   │   ├── __init__.py
│   │   ├── human_simulator.py         # Имитация человека
│   │   ├── browser_manager.py         # Camoufox lifecycle
│   │   ├── account_manager.py         # Ротация аккаунтов
│   │   └── base_state.py             # Crash-safe persistence
│   │
│   └── skills/
│       ├── group-finder/              # Агент 1: Поиск групп
│       │   ├── SKILL.md
│       │   ├── scripts/
│       │   │   ├── run_discovery.py    # Главный оркестратор
│       │   │   ├── google_dorker.py    # Google Dorking
│       │   │   ├── facebook_discoverer.py  # Скрейпинг Facebook
│       │   │   ├── telegram_discoverer.py  # Telegram API поиск
│       │   │   ├── result_manager.py   # Дедупликация
│       │   │   ├── liveness_scorer.py  # Оценка живости
│       │   │   └── requirements.txt
│       │   ├── assets/
│       │   │   └── config_template.json
│       │   ├── references/
│       │   │   ├── anti-ban-guide.md
│       │   │   └── facebook-methods.md
│       │   └── output/                # Результаты поиска
│       │
│       ├── group-poster/              # Агент 2: Постинг
│       │   ├── SKILL.md
│       │   ├── scripts/
│       │   │   ├── run_poster.py       # Главный оркестратор
│       │   │   ├── facebook_poster.py  # Facebook через Camoufox
│       │   │   ├── telegram_poster.py  # Telegram через Telethon
│       │   │   ├── content_spinner.py  # AI-генерация текстов
│       │   │   ├── posting_state.py    # Состояние кампании
│       │   │   ├── browser_manager.py  # (legacy, используй shared)
│       │   │   ├── human_simulator.py  # (legacy, используй shared)
│       │   │   ├── account_manager.py  # (legacy, используй shared)
│       │   │   └── requirements.txt
│       │   ├── assets/
│       │   │   └── config_template.json
│       │   ├── data/
│       │   │   └── ad.md              # 5 шаблонов рекламы
│       │   ├── references/
│       │   │   ├── anti-ban-posting-guide.md
│       │   │   └── facebook-posting-flow.md
│       │   └── results/
│       │
│       ├── fb-commenter/              # Агент 3: Комментирование
│       │   ├── SKILL.md
│       │   ├── scripts/
│       │   │   ├── run_commenter.py    # Главный оркестратор
│       │   │   ├── post_scanner.py     # Сканер постов
│       │   │   ├── comment_generator.py # AI-генерация комментариев
│       │   │   ├── comment_state.py    # Состояние
│       │   │   └── requirements.txt
│       │   ├── assets/
│       │   │   ├── config_template.json
│       │   │   └── comment_templates.md  # 15 шаблонов (5 категорий x 3)
│       │   ├── data/
│       │   │   └── target_groups.json  # Целевые группы
│       │   ├── references/
│       │   │   └── commenting-strategy.md
│       │   └── results/
│       │
│       ├── content-scheduler/         # Агент 4: Контент-календарь
│       │   ├── SKILL.md
│       │   ├── scripts/
│       │   │   ├── run_scheduler.py    # Главный оркестратор
│       │   │   ├── calendar_engine.py  # Логика 14-дневного плана
│       │   │   ├── post_templates.py   # LLM-промпты для 6 типов
│       │   │   ├── schedule_state.py   # Состояние
│       │   │   └── requirements.txt
│       │   ├── assets/
│       │   │   └── config_template.json
│       │   └── results/
│       │
│       └── fb-dm-responder/           # Агент 5: DM-воронка
│           ├── SKILL.md
│           ├── scripts/
│           │   ├── run_dm_responder.py  # 7 CLI-команд
│           │   ├── trigger_monitor.py   # Мониторинг триггеров
│           │   ├── dm_conversation.py   # Стейт-машина DM
│           │   ├── dm_state.py          # Pipeline состояние
│           │   └── requirements.txt
│           ├── assets/
│           │   └── config_template.json
│           ├── data/
│           │   ├── monitored_posts.json  # Посты для мониторинга
│           │   └── demo_queue.json       # Очередь демо
│           ├── references/
│           │   └── dm-flow-guide.md
│           └── results/
```

---

## FAQ и устранение неполадок

### Q: Куки Facebook устарели, что делать?
Войдите в Facebook в браузере, заново экспортируйте куки (`c_user` + `xs` + `datr` + `fr`). Куки живут 60-90 дней.

### Q: Получил FloodWaitError в Telegram
Это нормально. Система автоматически ждёт нужное время (1.2x от требуемого + jitter) и продолжает. Если FloodWait > 1 часа — остановитесь и продолжите позже.

### Q: Аккаунт Facebook заблокирован
1. Используйте другой аккаунт (система ротирует автоматически)
2. Уменьшите лимиты в конфиге: `max_posts_per_day: 10`, `comment_delay_min: 1800`
3. Дайте аккаунту отдых 24-48 часов
4. Проверьте, что прокси не заблокирован

### Q: Кампания прервалась, как продолжить?
Добавьте флаг `--resume` к любой команде. Все агенты поддерживают crash-safe resume через atomic JSON.

### Q: Как добавить новый аккаунт?
Добавьте запись в массив `accounts` в конфиге нужного агента:
```json
{
  "id": "fb_new_1",
  "platform": "facebook",
  "cookies_path": "cookies/fb_new_1.json",
  "proxy": "socks5://user:pass@new-proxy:1080",
  "warmup_level": "new",
  "max_posts_per_day": 5
}
```

### Q: Как запустить всё через AI-агента Claude?
Просто опишите что хотите на русском или английском. Claude читает `CLAUDE.md` и знает все команды:
- "Найди группы [ниша] в [локация]"
- "Начни 14-дневную кампанию"
- "Покажи pipeline лидов"
- "Сколько лидов в очереди на демо?"

### Q: Можно ли запустить только один агент?
Да, каждый агент независим. Можно использовать только discovery, только комментирование, или только DM-воронку.

### Q: Как работает `--dry-run`?
Выполняет все шаги кроме финального действия (публикации/отправки). Генерирует контент, показывает в терминале, но не постит в группы. Используйте перед каждой новой кампанией.

---

## Лицензия и отказ от ответственности

Этот инструмент предназначен для автоматизации маркетинговых задач. Используйте ответственно и соблюдайте правила платформ (Facebook Terms of Service, Telegram ToS). Авторы не несут ответственности за блокировку аккаунтов при нарушении лимитов безопасности.
