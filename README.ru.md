# shorts-autopilot

[Read in English / Читать на английском](README.md)

Автоматическая публикация одного вертикального шортса на **TikTok**, **Instagram Reels** и **YouTube Shorts** одним прогоном — с автоматической генерацией покадровых субтитров, анимированной кнопкой ПОДПИСАТЬСЯ и платформенной логикой описаний и хештегов. Обкатано в продакшене.

В репозитории две вещи, которые отлично работают вместе, но могут использоваться независимо:

- **Рабочий Python-пайплайн** (`scripts/`) — пять исполняемых скриптов, которые запускаются из терминала: сборка субтитров, три загрузчика и вспомогательные. Никакого редактора или IDE не нужно.
- **Скилл для Claude Code** (`.claude/skills/shorts-publish/`) — пять markdown-файлов, которые обучают [Claude Code](https://claude.ai/code) проводить весь цикл по фразе «публикуй шортс».

Используй то, что подходит твоему процессу — или оба варианта сразу.

## Что делает

Ты кладёшь вертикальный `001.mp4` в `shorts-video/ready-shorts/` и запускаешь одну команду (или говоришь «публикуй шортс» в Claude Code). Инструмент:

1. **Транскрибирует** видео (faster-whisper, word-level timestamps).
2. **Прожигает** динамические субтитры (белый текст + жёлтое активное слово + pop-scale подсветка) плюс анимированную красную кнопку ПОДПИСАТЬСЯ и капсулу с твоим `@handle` в верхней половине кадра, появляющиеся в рассчитанных окнах CTA (2-5 окон в зависимости от длительности).
3. **Генерирует описания, хештеги и CTA** для каждой платформы (только в Claude Code — см. секцию про скилл ниже). Скилл читает транскрипт, подбирает CTA-фразу со ссылкой на **твой** YouTube канал, выбирает 5-7 хештегов под нишу твоего канала + конкретный шортс, и записывает файл `text/NNN.md` с тремя секциями (TikTok / Instagram Reels / YouTube Shorts). Если ты без Claude Code — заполняешь этот файл вручную по готовым шаблонам.
4. **Загружает в TikTok** через Playwright + stealth — обрабатывает onboarding-попап, очищает auto-fill и кликает по hashtag-popup чтобы хештеги реально связались с алгоритмом.
5. **Загружает в Instagram Reels** через Playwright + stealth — выбирает 9:16, проходит шаги Crop/Edit, заполняет caption, жмёт Поделиться.
6. **Загружает в YouTube Shorts** через официальный Data API — сразу public, с обязательным `#Shorts` и правильной категорией.

Все три платформы получают **одно и то же** исходное видео, но **свой** caption и свой набор хештегов из единого markdown-файла на каждый шортс (`text/NNN.md`), который генерируется на шаге 3.

## Зачем это нужно

У каждой из трёх платформ есть раздражающие особенности, на разбор которых ушли недели и которые нигде не задокументированы:

- TikTok перекрывает любой текст, вставленный через `execCommand`, своим auto-fill replay — наивные скрипты в итоге публикуют имя файла как описание.
- Нажатие Enter для принятия hashtag-suggestion в TikTok = перенос строки в draft.js. Хештеги нужно **кликать** в popup, а не Enter-ить, иначе алгоритм их не свяжет с темой.
- Instagram крашит patchright на Chrome 147+, если использовать системный Chrome — обязателен bundled Chromium.
- YouTube Shorts не появится в shorts-shelf без `#Shorts` в описании, даже если видео вертикальное и до 60 секунд.

Этот репозиторий зашивает все эти обходные пути, чтобы ты не открывал их заново.

## Что понадобится

Перед стартом убедись, что у тебя есть всё из списка. Quick Start ниже исходит из того, что всё это уже подготовлено.

**На компьютере:**

- **Python 3.12** — faster-whisper наиболее стабилен на 3.12. Другие 3.x могут работать, но не тестировались.
- **ffmpeg** в PATH:
  - Windows: `winget install Gyan.FFmpeg`
  - macOS: `brew install ffmpeg`
  - Linux: `apt install ffmpeg` или `dnf install ffmpeg`
- **Google Chrome** (или Microsoft Edge) — твой «обычный» браузер. Используется только чтобы залогиниться в TikTok / Instagram и экспортировать cookies. Пайплайн **не управляет** этим Chrome — только один раз заимствует у него сессии.
- **Git** — чтобы склонировать репо.

**Расширение для браузера (один раз ставится в твой обычный Chrome):**

- **[Cookie-Editor](https://chromewebstore.google.com/detail/cookie-editor/hlkenndednhfkekhgcdicdfddnkalmdm)** — расширение для экспорта cookies из браузера в JSON. Используется один раз на каждую платформу: открываешь TikTok/Instagram → жмёшь иконку Cookie-Editor → Export as JSON → кладёшь файл в проект. Без этого расширения залить шортс на TikTok и Instagram нельзя.

**Активные аккаунты:**

- **TikTok** — залогинен в твоём обычном Chrome. Личные аккаунты подходят.
- **Instagram** — залогинен в твоём обычном Chrome. Personal / Creator / Business — все работают через web-флоу.
- **YouTube канал** — куда будут заливаться шортсы. С верифицированным телефоном (одноразовое требование YouTube перед любой загрузкой через API).

**Google Cloud (бесплатного тира хватает):**

- Google Cloud project с включённым **YouTube Data API v3** и **OAuth 2.0 Desktop client**. Используется чтобы получить долгоживущий refresh token. Пошагово в [docs/setup-youtube-oauth.md](docs/setup-youtube-oauth.md).

## Как работает публикация (под капотом)

У трёх платформ разные правила: две блокируют автоматизацию, одна её приветствует.

**TikTok и Instagram — браузерная автоматизация через Playwright.**

Загрузчики управляют реальным Chromium через [Playwright](https://playwright.dev/) — точнее, через [patchright](https://github.com/Kaliiiiiiiiii-Vinyzu/patchright), это форк Playwright со встроенным stealth-патчем (скрывает `navigator.webdriver`, CDP-маркеры, headless-сигналы). Чтобы залогиниться, скрипты читают cookies, которые ты заранее экспортировал из своего обычного Chrome через Cookie-Editor, и инжектят их в свежий patchright-Chromium профиль. Дальше скрипт прокликивает реальный UI загрузки — тот же путь, что прошёл бы человек.

Это единственный надёжный путь потому что:

- Ни TikTok, ни Instagram не предоставляют публичный API загрузки для личных аккаунтов.
- File injection из браузерных расширений и Selenium-стиля автоматизации детектится и блокируется. Stealth-патчи patchright — это разница между «работает» и «заблокировано».

Первичная настройка: **залогиниться в Chrome → поставить Cookie-Editor → экспортировать cookies → положить JSON-файлы в проект**. Это один раз на каждую платформу. Дальше сохранённый профиль (`scripts/.tiktok_profile/`, `scripts/.instagram_profile/`) держит залогиненность между запусками.

**YouTube — официальный Data API v3.**

Браузер не нужен. Загрузчик делает HTTPS-запрос с твоим OAuth refresh token. Refresh token получаешь один раз через стандартный Google OAuth flow, кладёшь в `.env`, дальше скрипт сам молча обменивает его на access token при каждой загрузке.

Поэтому setup идёт по двум разным путям:

- **TikTok / Instagram** — поставить Cookie-Editor, залогиниться в Chrome, экспортировать cookies, положить JSON-файлы в `scripts/`.
- **YouTube** — создать Google Cloud project, включить API, получить refresh token, вставить credentials в `.env`.

Оба пути расписаны пошагово в `docs/`.

## Быстрый старт

### 1. Установка зависимостей

```bash
git clone https://github.com/SilantevBitcoin/shorts-autopilot.git
cd shorts-autopilot
pip install -r requirements.txt
python -m patchright install chromium    # один раз: качает bundled Chromium для patchright
```

`pip install` подтягивает:

- **patchright** — stealth-форк Playwright; управляет Chromium для TikTok/Instagram загрузчиков.
- **faster-whisper** — speech-to-text, генерирует word-level таймкоды для субтитров.
- **google-api-python-client** + **google-auth** — общается с YouTube Data API.
- **Pillow** — генерирует PNG кнопки SUBSCRIBE.
- **python-dotenv** — загружает `.env` config.

Команда `patchright install chromium` качает пропатченный Chromium, который используют загрузчики. Запусти её один раз после установки — без неё TikTok и Instagram скрипты не запустятся.

### 2. Настройка сессии TikTok

Подробный гайд: [docs/setup-tiktok-cookies.md](docs/setup-tiktok-cookies.md). Кратко:

1. Открой свой обычный Chrome (или Edge), зайди на `https://www.tiktok.com`, залогинься.
2. Поставь расширение [Cookie-Editor](https://chromewebstore.google.com/detail/cookie-editor/hlkenndednhfkekhgcdicdfddnkalmdm), если ещё не поставил.
3. Кликни по иконке Cookie-Editor → **Export → Export as JSON**.
4. Сохрани результат как `scripts/tiktok_cookies.json` в этом проекте. Путь важен — загрузчик ищет именно его.
5. Проверка: `python scripts/upload_tiktok.py --check` должен напечатать `✓ Logged in. Ready to upload.`

### 3. Настройка сессии Instagram

Подробный гайд: [docs/setup-instagram-cookies.md](docs/setup-instagram-cookies.md). Кратко:

1. В том же обычном Chrome открой `https://www.instagram.com` и убедись что залогинен.
2. Cookie-Editor → **Export as JSON** ещё раз, на этот раз для Instagram.
3. Сохрани как `scripts/instagram_cookies.json`.
4. Проверка: `python scripts/upload_instagram.py --check` должен напечатать `✓ Logged into this profile. Ready to upload Reels.`

> ⚠ Закрой вкладки instagram.com в своём обычном Chrome перед запуском загрузчика. Пересекающиеся сессии могут привести к тому, что IG разлогинит одну из них.

### 4. Настройка YouTube API

Подробный гайд (~10 минут в первый раз): [docs/setup-youtube-oauth.md](docs/setup-youtube-oauth.md). Кратко:

1. Создай Google Cloud project в [Google Cloud Console](https://console.cloud.google.com).
2. Включи **YouTube Data API v3**.
3. Настрой OAuth consent screen (External, добавь свой Google-аккаунт как test user, потом сделай Publish чтобы токен не протухал каждые 7 дней).
4. Создай **OAuth 2.0 Client ID** типа **Desktop app**. Сохрани Client ID и Client Secret.
5. Запусти небольшой одноразовый helper-скрипт (приведён в гайде) чтобы получить refresh token. Он откроет браузер один раз, ты прокликаешь, скопируешь напечатанный токен.

### 5. Заполни `.env`

```bash
cp .env.example .env
```

Открой `.env` и вставь значения, собранные на шагах 2-4:

- `YOUTUBE_CLIENT_ID`, `YOUTUBE_CLIENT_SECRET`, `YOUTUBE_REFRESH_TOKEN` — с шага 4.
- `YOUTUBE_DEFAULT_LANGUAGE`, `YOUTUBE_CATEGORY_ID` — оставить дефолт или подкрутить.
- `TRANSCRIBE_LANGUAGE` — `en`, `ru`, `es` и т.п. (или `auto` для автодетекта).
- `BROWSER_TIMEZONE` и `BROWSER_LOCALE` — поставь под свою реальную таймзону/локаль чтобы fingerprint headless Chromium выглядел естественно.
- `FFMPEG_PATH` — оставь `ffmpeg` если он в PATH (рекомендую).

`HANDLE_TEXT` и `SUBSCRIBE_BUTTON_TEXT` заполняются на шаге 6 ниже.

### 6. Поставь handle и (опционально) локализуй кнопку SUBSCRIBE

Открой `.env` ещё раз и укажи:

- `HANDLE_TEXT=@your_handle` — капсула с социальным хэндлом, которая появляется под кнопкой SUBSCRIBE в собранном видео.
- `SUBSCRIBE_BUTTON_TEXT` — по умолчанию `SUBSCRIBE`. Меняй для локализации, например `ПОДПИСАТЬСЯ`, `SUSCRÍBETE`, `S'ABONNER`.
- `SUBSCRIBE_BUTTON_FONT` — абсолютный путь к heavy/black-weight TTF на твоей машине (примеры в `.env.example` под каждую ОС).

Если поменял `SUBSCRIBE_BUTTON_TEXT` или `SUBSCRIBE_BUTTON_FONT` — пересобери overlay-ассеты:

```bash
python scripts/_make_subscribe_png.py
python scripts/_make_subscribe_pulse.py
```

В репо уже лежит дефолтная английская кнопка `SUBSCRIBE` — если она тебя устраивает, шаг с пересборкой можно пропустить.

### 7. Расскажи инструменту о своём канале (один раз)

Скопируй `shorts-video/text/!channel.example.md` в `shorts-video/text/!channel.md` и заполни:

- **YouTube URL канала** — ОБЯЗАТЕЛЬНО. Без него CTA-ссылка в каждом шортсе будет битым плейсхолдером `{YT}`.
- **Тематика канала** (2-3 предложения) — опционально, но настоятельно рекомендуется. Скилл использует это чтобы подобрать базовые хештеги под тему канала. Если пропустить — хештеги берутся **только** из транскрипции конкретного шортса.

`!channel.md` в `.gitignore` — твои персональные данные не утекут в форк репо.

### 8. Кладёшь видео и публикуешь

**Вариант A — с Claude Code (полный автомат):**

Положи свой вертикальный mp4 (1080×1920, ≤ 60с) в `shorts-video/ready-shorts/` как `001.mp4`. В Claude Code напиши:

```text
публикуй шортс
```

Скилл `shorts-publish` берёт всё на себя: транскрипция → субтитры → генерация `text/001.md` (caption + хештеги по твоему `!channel.md`) → показывает на подтверждение → загрузка на все три платформы → запись URL в `state.json`.

**Вариант B — без Claude Code (вручную):**

```bash
# Положи вертикальный mp4 в shorts-video/ready-shorts/ как 001.mp4

# Напиши shorts-video/text/001.md — скопировав !post-template.md и заполнив
# описания + хештеги для каждой платформы вручную. CTA-фразу возьми из
# !cta.example.md и подставь {YT} = твой YouTube URL из !channel.md.

# Соберёшь финальную версию с субтитрами и overlay
py -3.12 scripts/burn_short.py 001

# Публикуешь на все три платформы (последовательно)
python scripts/upload_tiktok.py shorts-video/ready-shorts/001-s.mp4 --publish
python scripts/upload_instagram.py shorts-video/ready-shorts/001-s.mp4 --publish
python scripts/upload_youtube_shorts.py shorts-video/ready-shorts/001-s.mp4
```

Это весь цикл.

## Использование скилла Claude Code (рекомендуется)

Если ты пользуешься [Claude Code](https://claude.ai/code), в репо лежит скилл, который проводит весь цикл по одной фразе.

1. Скопируй `.claude/skills/shorts-publish/` в директорию `.claude/skills/` любого своего Claude Code проекта (или в глобальную `~/.claude/skills/`).
2. Убедись, что `shorts-video/text/!channel.md` заполнен (шаг 7 выше).
3. Внутри проекта пиши `публикуй шортс` (или `опубликуй 001`). Claude:
   - Удалит локальные mp4 предыдущего шортса (Stage 0).
   - Запустит `burn_short.py` для сборки `001-s.mp4` с субтитрами и CTA overlay (Stage 1).
   - **Сгенерирует `text/001.md`** — прочитает транскрипт, прочитает `!channel.md`, подберёт CTA-фразу со ссылкой на твой YouTube URL, выберет 5-7 хештегов (ниша канала + темы из транскрипта), напишет файл с тремя секциями и покажет тебе на подтверждение (Stage 2).
   - Загрузит на TikTok → Instagram → YouTube последовательно (Stages 3-5).
   - Обновит `state.json` с полученными ссылками.
   - Отчитается тремя URL'ами.

Скилл знает все платформенные ловушки (см. `.claude/skills/shorts-publish/TIKTOK.md`, `INSTAGRAM.md`, `YOUTUBE.md`, `RECOVERY.md`) и чего НЕЛЬЗЯ делать — самое главное, никогда не удалять посты на соцсетях, только ЛОКАЛЬНЫЕ mp4-файлы предыдущего шортса.

Если `!channel.md` отсутствует, скилл останавливается на Stage 2 и просит тебя его создать. Он не выдумает фейковый YouTube URL.

## Использование с другими AI-агентами (Codex, Cursor, Aider, ...)

Механизм скиллов Claude Code специфичен для Claude Code — другие AI-агенты не активируют автоматически `.claude/skills/shorts-publish/` по фразе «публикуй шортс». Для них в репо лежит [AGENTS.md](AGENTS.md) в корне — это конвенция, которую распознают [OpenAI Codex CLI](https://github.com/openai/codex), Cursor, Aider, Continue и большинство агентских инструментов.

`AGENTS.md` — короткий entry-point файл, который:

- Указывает агенту на авторитетную спецификацию скилла (`.claude/skills/shorts-publish/SKILL.md`).
- Перечисляет жёсткие правила (никогда не удалять посты, никогда не выдумывать YouTube URL, никогда не коммитить секреты и т.д.).
- Описывает структуру проекта, чтобы агент знал куда смотреть.

**Рекомендуемые триггерные фразы для не-Claude-Code агентов:**

```text
Read AGENTS.md, then publish my short following the 6-stage pipeline.
```

```text
Прочитай .claude/skills/shorts-publish/SKILL.md и опубликуй 001.
```

После этого одноразового указания GPT-агенты (Codex, Cursor, ...) ведут процесс почти на уровне Claude Code. Python-скрипты agent-agnostic — работают независимо от того, какой агент (или вообще никакой) их запускает.

Если у твоего агента есть своя конвенция (`.cursor/rules/` у Cursor, `CONVENTIONS.md` у Aider и т.д.) — сошлись из неё на `AGENTS.md`:

```markdown
# .cursor/rules/shorts-autopilot.md (пример)

Для публикации шортсов следуй правилам из [AGENTS.md](../../AGENTS.md).
```

## Структура репозитория

```text
shorts-autopilot/
├── README.md                       # английский (основной)
├── README.ru.md                    # этот файл
├── AGENTS.md                       # entry point для не-Claude-Code AI-агентов (Codex, Cursor и т.д.)
├── LICENSE                         # Modified MIT (см. секцию «Лицензия»)
├── .env.example                    # шаблон — скопировать в .env и заполнить
├── requirements.txt                # Python-зависимости
├── .claude/skills/shorts-publish/  # скилл Claude Code (5 markdown-файлов)
├── scripts/
│   ├── burn_short.py               # транскрибация + субтитры + CTA overlay
│   ├── upload_tiktok.py            # TikTok через Playwright
│   ├── upload_instagram.py         # IG Reels через Playwright
│   ├── upload_youtube_shorts.py    # YT через Data API
│   ├── _transcribe_words.py        # обёртка над faster-whisper
│   ├── _make_subscribe_pulse.py    # генерация pulse-MOV
│   └── _make_subscribe_png.py      # генерация статичного PNG SUBSCRIBE
├── shorts-video/
│   ├── ready-shorts/               # сюда кладёшь NNN.mp4
│   ├── trans/                      # автогенерируемые транскрипции
│   ├── text/                       # описания на каждый шортс + шаблоны
│   │   ├── !channel.example.md     # → скопировать в !channel.md и заполнить
│   │   ├── !cta.example.md         # пул CTA с плейсхолдерами
│   │   ├── !hashtags.example.md    # базовый пул хештегов
│   │   └── !post-template.md       # структура файла одного шортса
│   └── assets/                     # кнопка subscribe + pulse-анимация
└── docs/
    ├── setup-tiktok-cookies.md
    ├── setup-instagram-cookies.md
    └── setup-youtube-oauth.md
```

## Когда что-то ломается

Если посередине прогона что-то упало — в [.claude/skills/shorts-publish/RECOVERY.md](.claude/skills/shorts-publish/RECOVERY.md) лежат рецепты для шести самых частых поломок:

- `Connection closed while reading from the driver` (повреждённый профиль)
- TikTok caption показывает имя файла вместо твоего текста (auto-fill не очистился)
- Хештеги TikTok обычным текстом вместо жирного (popup не приняли)
- Браузер закрылся посреди загрузки с `TargetClosedError` (проблема Chrome 147+)
- «Что-то пошло не так — Повторите попытку» в TikTok Studio
- patchright не может установить Chromium

Там же есть встроенный stack health check, который можно гонять перед публикацией.

## Чего В этом репо НЕТ

- **Твоих видео.** `shorts-video/ready-shorts/*.mp4` в `.gitignore`. Ты их сам кладёшь.
- **Твоих описаний.** `shorts-video/text/NNN.md` в `.gitignore`. Скилл (или ты вручную) пишет их под каждый шортс.
- **Информации о твоём канале.** `shorts-video/text/!channel.md` в `.gitignore` — заполняешь один раз из `!channel.example.md`.
- **Твоих секретов.** `.env`, `tiktok_cookies.json`, `instagram_cookies.json`, `.tiktok_profile/`, `.instagram_profile/` — всё в `.gitignore`. **Никогда не коммить.**

## Ограничения

- **Только личные соцсети.** Instagram-путь идёт через web-автоматизацию, не Graph API — нормально для личных и Creator-аккаунтов, но не подходит для enterprise multi-user posting.
- **Транскрибация на любом языке faster-whisper.** Скрипт берёт язык из `TRANSCRIBE_LANGUAGE` в `.env`. Меняешь значение — меняется язык.
- **Один канал на инсталляцию.** Можно прогонять setup с разными `.env`-файлами под разные каналы, но скрипты читают `.env` из корня проекта, так что переключение через симлинк или копирование директорий.
- **Linux/macOS работает для Python-частей**, но cookie-setup предполагает наличие десктопного браузера. Для headless-серверов нужно адаптировать.

## Лицензия

Проект распространяется под лицензией **Modified MIT (Personal Use License)**. **Личное использование — бесплатно.** Коммерческое использование требует отдельной лицензии — точные формулировки в [LICENSE](LICENSE).

Контакты для коммерческого лицензирования:

- Email: **<silantievegor@gmail.com>**
- Telegram: **[@Silantev_youtube](https://t.me/Silantev_youtube)**

Если не уверен, попадает ли твой кейс под коммерческое использование — спроси перед тем, как использовать.

## Об авторе

Создано и поддерживается **Егором Силантьевым** — автор контента про AI/ML.

- YouTube: [@silantevegor](https://youtube.com/@silantevegor)
- Telegram: [@AI_Silantev](https://t.me/AI_Silantev)

Если это сэкономило тебе пару выходных, звезда репо или подписка на канал — приветствуется. Issues и pull requests тоже.

## Контрибуция

Issues и pull requests welcome, особенно:

- Селекторы, которые ломаются после UI-обновлений TikTok / IG
- Локализация subscribe-overlay для не-латинских шрифтов
- Поддержка дополнительных языков в `_transcribe_words.py`

Issues с коммерческими запросами по лицензии не открывай — почта быстрее.
