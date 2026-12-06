# Cinema Platform — онлайн-кінотеатр

Курсова робота з дисципліни «Документування програмного забезпечення та шаблони проектування»
(НУ «Львівська політехніка»), варіант 17 «Онлайн-кінотеатр».

Вебзастосунок для перегляду фільмів і серіалів: каталог із пошуком і фільтрами, відтворення HLS у кількох якостях,
підписки Free (з рекламою) і Premium (без реклами, до 1080p), рекомендації за переглядами, «Вибране» і
адмін-частина зі звітами. Архітектура шарова, з сімома GoF-патернами.

![Головна сторінка: рекомендації і популярне](docs/screenshots/01-home-recommendations.png)

## Зміст

- [Можливості](#можливості)
- [Стек](#стек)
- [Швидкий старт (Docker)](#швидкий-старт-docker)
- [Облікові записи](#облікові-записи)
- [Локальна розробка без Docker](#локальна-розробка-без-docker)
- [Тести і перевірки](#тести-і-перевірки)
- [Структура репозиторію](#структура-репозиторію)
- [GoF-патерни](#gof-патерни)
- [Документація](#документація)
- [Відомі спрощення і можливі покращення](#відомі-спрощення-і-можливі-покращення)
- [Типові проблеми](#типові-проблеми)

## Можливості

**Глядач**
- Каталог фільмів і серіалів: назва, жанри, рік, країна, рейтинг, постер, опис; сезони й епізоди серіалів.
- Пошук за текстом і фільтри за жанром, роком, країною, типом і рейтингом; сортування і пагінація.
- Реєстрація, вхід (JWT access + refresh), профіль.
- Перегляд онлайн через HLS (360p / 720p / 1080p) з продовженням з місця зупинки.
- Плани: «Безкоштовний» — до 720p і реклама перед відео; «Преміум» — до 1080p без реклами, 99 грн / 30 днів.
- Оплата Premium через тестовий платіжний шлюз (результат оплати обирає сам користувач), історія платежів,
  скасування підписки, сповіщення.
- «Вибране», «Продовжити перегляд», персональні рекомендації та блок «Схожі тайтли».

**Адміністратор** (розділ `/admin`)
- Керування каталогом: тайтли, жанри, сезони, епізоди, постери, завантаження відео з конвертацією в HLS.
- Користувачі: видача й скасування Premium; платежі: завершення `pending`-оплат.
- Дашборд з KPI і звіти з графіками та експортом у CSV: популярні фільми й жанри, активність користувачів,
  доходи від підписок.
- Налаштування рекомендацій (стратегія за замовчуванням, ваги гібрида, вікно популярності) і часовий пояс звітів.

## Стек

| Частина | Технології |
|---|---|
| Backend | Python 3.12, FastAPI, SQLAlchemy 2.0, Alembic, Pydantic v2, JWT (python-jose), pytest |
| База даних | PostgreSQL 16 |
| Frontend | React 19 + TypeScript, Vite, React Router, TanStack Query, hls.js, Recharts, Tailwind CSS, Vitest |
| Відео | ffmpeg → HLS (H.264 + AAC, сегменти по 6 с) |
| Оплата | mock-шлюз за інтерфейсом `PaymentGateway` (патерн Adapter) |
| Інфраструктура | Docker Compose: `db` (PostgreSQL), `backend` (uvicorn + ffmpeg), `frontend` (nginx) |

## Швидкий старт (Docker)

Потрібен лише [Docker Desktop](https://www.docker.com/products/docker-desktop/) (Windows, macOS) або Docker Engine
з плагіном Compose (Linux). Docker має бути запущений. Вільні порти: 8080, 8000, 5432.

```bash
git clone https://github.com/MatskoDanylo/Software-doc-design-coursework.git cinema-platform
cd cinema-platform
cp .env.example .env
docker compose up --build -d
```

У PowerShell третя команда — `Copy-Item .env.example .env`.

Після цього відкрийте <http://localhost:8080>.

Перший запуск триває кілька хвилин: збираються образи, а бекенд застосовує міграції, завантажує демо-каталог і
40 демо-користувачів та генерує через ffmpeg демо-відео в HLS. Команда `docker compose up` чекає, доки бекенд стане
healthy, і лише потім запускає фронтенд. Хід старту видно в логах:

```bash
docker compose logs -f backend
```

| Адреса | Що там |
|---|---|
| <http://localhost:8080> | вебзастосунок (SPA через nginx) |
| <http://localhost:8080/admin> | адмін-частина |
| <http://localhost:8080/docs> | Swagger UI (те саме, що <http://localhost:8000/docs>) |
| <http://localhost:8080/api/health> | перевірка стану API |

Повторний `docker compose up -d` стартує за секунди: демо-дані й відео не перестворюються, якщо вони вже є.

Корисні команди:

```bash
docker compose ps                 # стан контейнерів
docker compose down               # зупинити, дані зберігаються
docker compose down -v            # зупинити і видалити БД та відео (наступний старт — з нуля)
docker compose exec backend python -m app.tools.grant_premium demo.user05@example.com
```

Налаштування — у `.env` (шаблон із коментарями: [.env.example](.env.example)): порти, пароль БД, `SECRET_KEY`,
адміністратор, `PAYMENTS_MOCK_ENABLED`, `SEED_DEMO`. Значення в шаблоні безпечні лише для локального демо.

## Облікові записи

| Роль | Електронна пошта | Пароль |
|---|---|---|
| Адміністратор | `ADMIN_EMAIL` з `.env` (за замовчуванням `admin@example.com`) | `ADMIN_PASSWORD` (за замовчуванням `admin12345`) |
| Демо-користувачі | `demo.user01@example.com` … `demo.user40@example.com` | `demo12345` |

Демо-дані детерміновані: 8 користувачів уже мають активний Premium (`demo.user11`, `13`, `16`, `22`, `28`, `31`,
`34`, `37`), решта на плані Free — зокрема `demo.user01` … `demo.user10`. Можна також зареєструвати новий акаунт.

**Як отримати Premium через тестову оплату.**
1. Увійдіть як користувач Free (наприклад, `demo.user05@example.com`) або зареєструйтесь.
2. Відкрийте «Тарифи» (<http://localhost:8080/pricing>) і натисніть «Оформити Преміум».
3. На сторінці оплати оберіть результат: «Успішна оплата» — Premium активується одразу; «Очікує підтвердження» —
   платіж залишиться `pending`, його можна завершити пізніше самому або адміністратору в «Адмінка → Платежі»;
   «Відхилено банком» — платіж `failed`, підписка не зміниться.
4. Після успішної оплати плеєр показує 1080p без реклами, а у сповіщеннях з'являється «Підписку Преміум
   активовано до …».

Вибір результату доступний лише при `PAYMENTS_MOCK_ENABLED=true` (так у `.env.example`).

## Локальна розробка без Docker

Потрібні Python 3.12+, Node.js 24 (npm 11), ffmpeg у `PATH` (для відео) і Docker для PostgreSQL. Команди для
PowerShell з кореня репозиторію.

**База даних** (кореневий `.env` потрібен і тут, бо compose читає з нього пароль і порт):

```powershell
Copy-Item .env.example .env
docker compose up -d db
```

**Backend** (<http://localhost:8000>, Swagger — <http://localhost:8000/docs>):

```powershell
cd backend
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
Copy-Item .env.example .env
.venv\Scripts\python -m alembic upgrade head
.venv\Scripts\python -m app.seed --demo-activity
.venv\Scripts\python -m app.tools.demo_media
.venv\Scripts\python -m uvicorn app.main:app --reload
```

`backend/.env` налаштований на БД з `localhost:5432` і теку `../media`. Якщо змінили `POSTGRES_PASSWORD` чи
`DB_PORT` у кореневому `.env`, оновіть і `DATABASE_URL` у `backend/.env`.

**Frontend** (<http://localhost:5173>, Vite проксіює `/api` і `/media` на `:8000`):

```powershell
cd frontend
npm ci
npm run dev
```

**Команди бекенду** (з теки `backend`, через `.venv\Scripts\python`):

| Команда | Що робить |
|---|---|
| `python -m app.seed` | плани Free / Premium і адміністратор |
| `python -m app.seed --demo` | плюс демо-каталог: 12 жанрів, 25 фільмів, 6 серіалів |
| `python -m app.seed --demo-activity` | плюс 40 демо-користувачів з історією переглядів, Вибраним і платежами за 90 днів (повторний запуск перестворює лише їх) |
| `python -m app.tools.demo_media [--titles 5] [--episodes 3] [--force]` | генерує демо-відео через ffmpeg і конвертує в HLS |
| `python -m app.tools.rebuild_stats` | перераховує статистику переглядів `title_stats` з історії |
| `python -m app.tools.grant_premium <email> [--days N]` | видає Premium без оплати |
| `python -m app.tools.demo_status` | код виходу 0, якщо каталог уже заповнений (використовує entrypoint контейнера) |

## Тести і перевірки

Backend (тести використовують окрему БД `cinema_test`, вона створюється автоматично в контейнері `db`):

```powershell
cd backend
.venv\Scripts\python -m pytest --cov=app --cov-report=term-missing
.venv\Scripts\python -m ruff check .
.venv\Scripts\python -m ruff format --check .
.venv\Scripts\python -m mypy
```

Frontend:

```powershell
cd frontend
npm run lint
npm run typecheck
npm run test:coverage
npm run build
```

Скріншоти інтерфейсу для звіту (Playwright, файли в `docs/screenshots/`): `npm run screenshots` у теці `frontend`
при запущених бекенді й `npm run dev`. Для стеку в Docker:
`$env:APP_URL="http://localhost:8080"; $env:API_URL="http://localhost:8080"; npm run screenshots`.

Підсумкові цифри (близько 600 тестів бекенду з покриттям 98 %, 164 тести фронтенду) — у [docs/QUALITY.md](docs/QUALITY.md),
ручний наскрізний чекліст — у [docs/MANUAL_TEST.md](docs/MANUAL_TEST.md).

## Структура репозиторію

```
.
├── docker-compose.yml        db + backend + frontend
├── .env.example              налаштування compose (скопіювати в .env)
├── backend/
│   ├── Dockerfile, docker-entrypoint.sh
│   ├── alembic/              міграції БД
│   ├── app/
│   │   ├── api/              роутери FastAPI (Controller), DI, обробка помилок
│   │   ├── services/         бізнес-логіка, звіти (Template Method)
│   │   ├── patterns/         Builder, Proxy, Factory Method, Adapter, Strategy
│   │   ├── core/             налаштування, безпека, EventBus (Observer)
│   │   ├── repositories/     доступ до даних (SQLAlchemy)
│   │   ├── models/, schemas/ ORM-моделі і Pydantic-схеми
│   │   ├── tools/            CLI: демо-відео, Premium, статистика
│   │   └── seed.py           плани, адміністратор, демо-дані
│   └── tests/                pytest
├── frontend/
│   ├── Dockerfile, nginx.conf
│   ├── src/                  сторінки, API-клієнт, плеєр, адмінка, звіти
│   └── scripts/              Vitest-обгортка, скріншоти (Playwright)
├── docs/
│   ├── ARCHITECTURE.md       архітектура, модель даних, патерни
│   ├── QUALITY.md            тести, покриття, лінтери
│   ├── MANUAL_TEST.md        ручний чекліст
│   └── uml/                  PlantUML-джерела і PNG/SVG діаграм
└── media/                    відео й постери в локальній розробці (у Docker — том media)
```

Залежності шарів спрямовані вниз: `api → services → repositories → models`; сервіси залежать від абстракцій
(протоколів), а не від конкретних реалізацій.

## GoF-патерни

| Патерн | Де в коді | Для чого | Діаграма |
|---|---|---|---|
| Builder | [`patterns/title_query_builder.py`](backend/app/patterns/title_query_builder.py) | покрокова побудова запиту пошуку з фільтрами | [pattern_builder](docs/uml/pattern_builder.png) |
| Proxy | [`patterns/playback_proxy.py`](backend/app/patterns/playback_proxy.py) | перевірка доступу перед видачею стріму, обмеження якості й реклама за планом | [pattern_proxy](docs/uml/pattern_proxy.png) |
| Observer | [`core/events.py`](backend/app/core/events.py), [`event_wiring.py`](backend/app/event_wiring.py) | доменні події: оплата → підписка → сповіщення, перегляд → статистика | [pattern_observer](docs/uml/pattern_observer.png) |
| Factory Method | [`patterns/plan_factory.py`](backend/app/patterns/plan_factory.py) | політики планів Free / Premium: якість, реклама, ціна, тривалість | [pattern_factory_method](docs/uml/pattern_factory_method.png) |
| Adapter | [`patterns/payment_gateway.py`](backend/app/patterns/payment_gateway.py) | `PaymentGateway` над несумісним API платіжного провайдера | [pattern_adapter](docs/uml/pattern_adapter.png) |
| Strategy | [`patterns/recommendation.py`](backend/app/patterns/recommendation.py) | алгоритми рекомендацій: популярність, жанри, схожість, гібрид | [pattern_strategy](docs/uml/pattern_strategy.png) |
| Template Method | [`services/reports.py`](backend/app/services/reports.py) | спільний скелет трьох звітів: період → дані → агрегація → підсумки | [pattern_template_method](docs/uml/pattern_template_method.png) |

Оглядова діаграма класів із кольоровим позначенням патернів: [docs/uml/classes_overview.png](docs/uml/classes_overview.png).
Детальний опис кожного патерна (проблема, ролі GoF, код використання, чому саме він) — у
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md#3-патерни-і-взаємодія).

## Документація

- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — актори, модель даних, патерни, оплата, HLS, звіти, розгортання.
- [docs/uml/README.md](docs/uml/README.md) — усі UML-діаграми (Use Case, класи, ER, послідовності, компоненти) з описом
  і командами рендеру.
- [docs/QUALITY.md](docs/QUALITY.md) — тести, покриття, лінтери, типізація.
- [docs/MANUAL_TEST.md](docs/MANUAL_TEST.md) — ручна наскрізна перевірка.

## Відомі спрощення і можливі покращення

| Спрощення | Чому так | Як покращити |
|---|---|---|
| Оплата через mock-шлюз, результат обирає користувач | навчальний проєкт без реального еквайрингу | новий адаптер `PaymentGateway` (LiqPay, monobank, Stripe) і обробка webhook; `BillingService` не зміниться |
| Mock-провайдер тримає invoice у пам'яті процесу | достатньо для демо; сервіс відновлює оплату після рестарту | зберігати стан у провайдера або в БД; кілька воркерів uvicorn |
| Проксі контролює лише `master.m3u8`, варіантні плейлисти й сегменти `.ts` віддаються статично | бізнес-правила застосовуються на рівні, з яким працює плеєр | підписані URL з терміном дії (HMAC), nginx `secure_link` / `X-Accel-Redirect`, AES-128 для сегментів |
| Токен доступу передається в query (`?access_token=`) для маршруту маніфесту | hls.js сам завантажує маніфест і не завжди може додати заголовок | короткоживучий одноразовий токен для відтворення або cookie з `SameSite`; `xhrSetup` у hls.js |
| Транскодування — у `BackgroundTasks` процесу API | без додаткової інфраструктури | черга задач (Celery / RQ) з повторними спробами і прогресом |
| `watch_history` зберігає лише останній стан перегляду | простіша модель і запити | журнал подій переглядів для точних часових рядів і популярності |
| Демо-відео — синтетичні кліпи `testsrc2` | працює без інтернету і без авторських прав | завантажити власні відео через адмін-частину |
| HTTP без TLS | локальне демо | TLS на nginx або зовнішньому балансувальнику, `Secure`-налаштування |

## Типові проблеми

**`Bind for 0.0.0.0:5432 failed: port is already allocated`** (або 8000 / 8080). Порт зайнятий іншим процесом
(локальний PostgreSQL, інший проєкт). Змініть `DB_PORT`, `BACKEND_PORT` або `FRONTEND_PORT` у `.env` і повторіть
`docker compose up -d`. Знайти процес у PowerShell: `Get-NetTCPConnection -LocalPort 5432 | Select-Object OwningProcess`.

**`error during connect` / `Cannot connect to the Docker daemon`.** Docker Desktop не запущений. Запустіть його й
дочекайтеся статусу «Engine running».

**`required variable SECRET_KEY is missing a value`.** Немає файлу `.env` у корені. Виконайте
`cp .env.example .env` (PowerShell: `Copy-Item .env.example .env`).

**Перший `docker compose up --build` довгий.** Завантажуються базові образи, встановлюються залежності Python і npm,
бекенд генерує демо-відео (кілька хвилин). Це одноразово: наступні старти використовують кеш і готові дані. Хід
видно в `docker compose logs -f backend`.

**`dependency failed to start: container ... backend is unhealthy`.** Подивіться `docker compose logs backend`.
Найчастіше причина — неправильні значення в `.env` (наприклад, спецсимволи в `POSTGRES_PASSWORD`) або БД, створена
зі старим паролем: `docker compose down -v` і запуск заново.

**Сторінка оплати не дає обрати результат.** У `.env` має бути `PAYMENTS_MOCK_ENABLED=true`, після зміни —
`docker compose up -d`.

**Немає відео в плеєрі («Відео ще не готове»).** Демо-відео є лише в перших 5 фільмів і 3 епізодів. Згенерувати
ще: `docker compose exec backend python -m app.tools.demo_media --titles 10`.
