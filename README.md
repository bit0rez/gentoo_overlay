# bit0rez Gentoo Overlay

Персональный Gentoo-оверлей с пакетами, которых нет в основном дереве Gentoo,
или с более свежими версиями приложений.

Это неофициальный репозиторий. Ebuild-файлы для сторонних приложений не
поддерживаются Gentoo или разработчиками этих приложений.

## Пакеты

| Пакет | Описание |
| --- | --- |
| `app-misc/agent-beacon-bin` | Agent Beacon — сбор телеметрии и просмотр истории сессий AI-агентов |
| `app-misc/agent-lsp` | MCP-сервер, объединяющий языковые серверы в рабочие процессы для AI-агентов |
| `app-misc/beads` | Распределённый issue tracker и постоянная память для AI-агентов |
| `app-misc/graphify` | Локальный граф знаний и MCP-сервер по исходному коду и документации |
| `app-misc/qmd` | Гибридный поиск по Markdown и MCP-сервер tobi/qmd; модели загружаются отдельно |
| `app-misc/qmd-mcp` | OpenRC-сервис QMD MCP с общим системным индексом |
| `app-misc/rtk` | CLI-прокси, сокращающий расход токенов AI-агентов за счёт фильтрации вывода команд |
| `app-misc/zeroclaw` | CLI, TUI, веб-интерфейс и опциональное desktop-приложение ZeroClaw |
| `app-office/holst-bin` | Holst — онлайн-доска для совместной работы |
| `app-office/obsidian` | Obsidian — база знаний на основе Markdown, включая Obsidian CLI |
| `dev-db/clickhouse-client` | Клиент ClickHouse |
| `dev-db/clickhouse-common-static` | Статические компоненты ClickHouse |
| `dev-util/chatgpt-bin` | Официальное desktop-приложение ChatGPT с поддержкой Codex |
| `dev-util/codex` | Codex CLI со сборкой из исходников |
| `dev-util/codex-bin` | Готовый бинарный пакет Codex CLI из официальных GitHub Releases |
| `dev-util/crit-bin` | Crit — ревью планов, Git-диффов и запущенных веб-приложений в браузере |
| `dev-util/github-cli` | Официальный GitHub CLI (`gh`) |
| `dev-util/kimi-code-bin` | Готовый бинарный пакет Kimi Code CLI; команда `kimi` |
| `dev-util/kimi-code-desktop-bin` | Официальное desktop-приложение Kimi Code; команда `kimi-code` |
| `dev-util/okflint` | Линтер документации в формате OKF; команда `okflint` |
| `dev-util/openknowledge-bin` | OpenKnowledge: проверка и поиск знаний в Git, MCP runtime; команды `openknowledge` и `okn` |
| `dev-util/sourcecraft-cli` | CLI платформы SourceCraft (`src`) |
| `media-sound/yandex-music` | Официальное desktop-приложение Яндекс Музыки |
| `media-sound/yandex-music-rs` | Неофициальный клиент Яндекс Музыки на Rust и Slint |
| `net-im/ktalk` | Desktop-приложение Контур.Толк |
| `net-im/max` | Официальное desktop-приложение MAX |
| `net-misc/restish` | CLI для REST API с поддержкой OpenAPI |
| `net-proxy/sing-box-bin` | Официальная сборка sing-box для amd64 с поддержкой исходящих SSH-подключений |
| `net-proxy/tun2socks` | **Замаскирован** из-за высокой нагрузки на SSH-сервер при работе через туннель |
| `virtual/codex` | Выбор бинарного Codex CLI или сборки из исходников через USE-флаг `binary` |

Portage автоматически устанавливает системные учётные записи и группы для QMD
(`acct-user/qmd`, `acct-group/qmd`) и sing-box (`acct-user/sing-box`,
`acct-group/sing-box`).

Вспомогательные Python-зависимости поставляются в `dev-python/mcp`,
`dev-python/mcp-types`, `dev-python/sse-starlette` и пакетах
`dev-python/tree-sitter-*` с грамматиками языков для graphify.

## Подключение

Установите `eselect-repository`, если он ещё не установлен:

```sh
emerge --ask app-eselect/eselect-repository
```

Добавьте репозиторий из одного из источников и синхронизируйте его. GitHub:

```sh
eselect repository add bit0rez git \
  https://github.com/bit0rez/gentoo_overlay.git
emaint sync -r bit0rez
```

Или SourceCraft:

```sh
eselect repository add bit0rez git \
  https://git@git.sourcecraft.dev/bit0rez/gentoo-overlay.git
emaint sync -r bit0rez
```

Проверить подключение можно командой:

```sh
eselect repository list
```

## Установка

Например:

```sh
emerge --ask app-misc/agent-beacon-bin
emerge --ask app-misc/agent-lsp
emerge --ask app-misc/beads
emerge --ask app-misc/graphify
emerge --ask app-misc/qmd
emerge --ask app-misc/qmd-mcp
emerge --ask app-misc/zeroclaw
emerge --ask app-office/holst-bin
emerge --ask app-office/obsidian
emerge --ask dev-util/chatgpt-bin
emerge --ask dev-util/crit-bin
emerge --ask dev-util/github-cli
emerge --ask dev-util/kimi-code-bin
emerge --ask dev-util/kimi-code-desktop-bin
emerge --ask dev-util/openknowledge-bin
emerge --ask dev-util/okflint
emerge --ask dev-util/sourcecraft-cli
emerge --ask media-sound/yandex-music
emerge --ask media-sound/yandex-music-rs
emerge --ask net-im/ktalk
emerge --ask net-im/max
emerge --ask net-proxy/sing-box-bin
```

`app-misc/agent-beacon-bin` устанавливает `beacon` и его вспомогательные
бинарники со стабильными keyword'ами для `amd64` и `arm64`. Версию можно
проверить командой `beacon version`. Сбор телеметрии настраивается отдельно по
[инструкции Agent Beacon для Linux](https://docs.asymptotelabs.ai/platforms/linux#user-mode-install).

`dev-util/crit-bin` устанавливает команду `crit` для `amd64` и `arm64`.
Бинарник для `amd64` требует glibc 2.34 или новее. Чтобы открыть план
в браузере, выполните `crit plan.md`. Для подключения навыков Codex
запустите `crit install codex` в корне проекта.

`app-misc/agent-lsp` устанавливает MCP-сервер, но не сами языковые серверы.
Установите нужные серверы для своих языков, затем запустите настройку:

```sh
agent-lsp init
agent-lsp doctor
```

`dev-util/chatgpt-bin` доступен для `amd64` и требует glibc >= 2.35.
После установки ChatGPT можно запустить командой `chatgpt` или из меню приложений.

`media-sound/yandex-music-rs` доступен для `amd64` и `arm64` с glibc >= 2.35.
Клиент запускается командой `yamusic-rs` или из меню приложений.

Пакеты Kimi Code доступны для `amd64` с glibc: CLI требует glibc >= 2.28,
desktop-приложение — glibc >= 2.34. После установки CLI запускается командой
`kimi`, desktop-приложение — командой `kimi-code` или из меню приложений.

`dev-util/openknowledge-bin` устанавливает готовые бинарники OpenKnowledge
для `amd64` и `arm64` со стабильными keyword'ами. Доступны две команды:
`openknowledge` и его алиас `okn`. Проверить версию и начать настройку базы
знаний можно так:

```sh
okn version
okn setup
```

Документация и уведомления о лицензиях устанавливаются в
`/usr/share/doc/openknowledge-bin-<версия>/`.

`dev-util/okflint` устанавливает команду `okflint` для проверки документов
в Open Knowledge Format (OKF), включая структуру манифеста и ссылки.
Пакет доступен со стабильными keyword'ами `amd64` и `arm64`.

Скопируйте пример манифеста из
`/usr/share/doc/okflint-<версия>/examples/manifest.example.yaml`, настройте
его под свою базу знаний и запустите проверку:

```sh
okflint validate --manifest /path/to/my-base/okf-base.yaml /path/to/my-base
```

Пакет `net-proxy/sing-box-bin` для amd64 с glibc устанавливает CLI, сервис
OpenRC и автодополнение для Bash, Zsh и Fish. Библиотека Cronet для NaiveProxy
в пакет не входит.

С ревизии `1.14.10-r1` Portage устанавливает `acct-user/sing-box` и
`acct-group/sing-box`. OpenRC запускает сервис от `sing-box:sing-box`
без интерактивного входа. Для управления TUN и маршрутами процесс получает
`CAP_NET_ADMIN`. Включён `NoNewPrivileges`. У самого бинарника нет файловых
capabilities. Не добавляйте обычных пользователей в группу сервиса, она
даёт доступ к секретам.

Перед запуском откройте `/etc/sing-box/config.json`. В разделе
[SSH](https://sing-box.sagernet.org/configuration/outbound/ssh/) замените
тестовый адрес `192.0.2.1` и имя пользователя `replace-me`. Замените заглушку в `host_key`
на проверенный публичный ключ сервера. При необходимости измените порт.
Добавьте `"private_key_path": "/etc/sing-box/id_ed25519"` или поле `password`.
Путь к конфигурации сервиса
задаётся переменной `SING_BOX_CONFIG` в `/etc/conf.d/sing-box`.

При обновлении с `1.14.10` до перезапуска проверьте, что OpenRC использует
новый init-скрипт. Portage может сохранить старые права изменённого конфига.
Установите для действующего конфига и отдельного ключа сервиса владельца
`root:sing-box` и режим `0640`. Для ключа подставьте путь из `private_key_path`.
При авторизации по паролю пропустите команды для ключа. Группе нужен доступ
на проход по родительским каталогам. Не открывайте ей личный каталог `~/.ssh`.

```sh
chown root:sing-box /etc/sing-box/config.json
chmod 0640 /etc/sing-box/config.json
chown root:sing-box /etc/sing-box/id_ed25519
chmod 0640 /etc/sing-box/id_ed25519
```

Сначала проверьте чтение конфигурации и ключа от имени сервиса. Для уже
запущенного сервиса после успешной проверки используйте `restart` вместо `start`.

```sh
setpriv --reuid=sing-box --regid=sing-box --clear-groups --no-new-privs \
  --bounding-set=-all --inh-caps=-all --ambient-caps=-all \
  sing-box check -c /etc/sing-box/config.json
rc-service sing-box start
rc-update add sing-box default
```

После запуска проверьте пользователя процесса и маршруты TUN. По умолчанию
при включённом `auto_route` sing-box использует отдельную таблицу `2022`.

```sh
ps -C sing-box -o user,group,pid,comm
ip rule show
ip route show table 2022
```

Сервис проверяет наличие `/dev/net/tun` и конфигурацию перед запуском.
По умолчанию [TUN](https://sing-box.sagernet.org/configuration/inbound/tun/)
создаёт интерфейс `sb-tun0` с адресом `172.19.0.1/30`. Автоматическая
маршрутизация и настройка DNS выключены. Чтобы направить TCP-трафик
выбранной сети через SSH, задайте во входящем подключении `"auto_route": true`
и `"route_address": ["10.20.0.0/16"]`, заменив пример своей подсетью.
Адрес SSH-сервера оставьте вне этой подсети. SSH outbound не передаёт UDP.

`net-proxy/tun2socks` замаскирован для всех версий из-за проблем с поддержкой
SSH-туннелей, которые приводят к высокой нагрузке на сервер.

Если пакет уже установлен, укажите прокси и параметры TUN-интерфейса
в `/etc/tun2socks/config.yaml`. Затем добавьте сервис в автозагрузку и запустите
его:

```sh
rc-update add tun2socks default
rc-service tun2socks start
```

По умолчанию используется `socks5://127.0.0.1:1080`. Сервис не изменяет
системные маршруты, если команды настройки маршрутизации не заданы явно.

`app-misc/graphify` устанавливает локальный CLI, MCP-сервер и грамматические
модули tree-sitter для Go, Rust, TypeScript, Lua, JavaScript, Kotlin, C, C++,
Java, Python, SQL, YAML, Ruby, C#, Scala, PHP, Swift, Zig, PowerShell,
Elixir, Objective-C, Julia, Verilog, Fortran и Groovy. Запустить MCP-сервер
для готового графа можно так:

```sh
graphify-mcp graphify-out/graph.json --transport stdio
```

ZeroClaw Desktop доступен на `amd64` с glibc и устанавливается с USE-флагом
`desktop`:

```sh
USE=desktop emerge --ask app-misc/zeroclaw
```

Стабильные keyword'ы определены непосредственно в ebuild. Для архитектур,
помеченных `~arch`, потребуется соответствующая запись в
`/etc/portage/package.accept_keywords`.

Для Codex CLI установите `virtual/codex`. По умолчанию включён USE-флаг
`binary`, выбирающий `dev-util/codex-bin`; `-binary` выбирает `dev-util/codex`:

```sh
emerge --ask virtual/codex
USE="-binary" emerge --ask virtual/codex
```

Для постоянного выбора сборки из исходников добавьте `virtual/codex -binary`
в `/etc/portage/package.use`. Пакеты доступны со стабильными keyword'ами
`amd64` и `arm64`. Бинарный пакет требует glibc >= 2.28 для голосового
компонента. Начиная с 0.163.0 он поставляется без встроенного zsh.
Для сборки Codex 0.174.0 нужен Rust >= 1.99.1. Исходная и бинарная
реализации конфликтуют, поскольку устанавливают одинаковые команды и
каталог ресурсов.

Если реализация ранее была установлена напрямую и записана в `@world`,
перед переходом на виртуальный пакет уберите её из выбранных пакетов:

```sh
emerge --deselect dev-util/codex dev-util/codex-bin
emerge --ask virtual/codex
```

`--deselect` не удаляет установленный пакет; Portage заменит конфликтующую
реализацию при установке выбранного варианта через `virtual/codex`.

## QMD MCP

Начиная с 2.8.3 пакет использует `tobi/qmd`. Прежний Rust-пакет
`qntx-labs/qmd` имеет другой формат конфигурации и индекса: коллекции нужно
добавить заново и переиндексировать. Автоматической миграции нет; старое
состояние сохраняется.

Обычный CLI использует XDG-каталоги вызывающего пользователя. OpenRC-сервис
работает от пользователя `qmd` и хранит отдельное состояние в
`/var/lib/qmd/tobi`. Модели не включены в пакет: их загружает `qmd pull`.
В overlay поставляется CPU-бэкенд для `amd64` с glibc.

После установки `app-misc/qmd-mcp` создайте каталоги от root и откройте
оболочку пользователя сервиса:

```sh
install -d -o qmd -g qmd -m 0770 /var/lib/qmd/tobi/cache \
  /var/lib/qmd/tobi/config/qmd
su -s /bin/sh qmd
```

В этой оболочке задайте окружение сервиса и подготовьте индекс. Пользователь
`qmd` должен иметь доступ на чтение к выбранным документам:

```sh
export XDG_CACHE_HOME=/var/lib/qmd/tobi/cache
export XDG_CONFIG_HOME=/var/lib/qmd/tobi/config
export QMD_CONFIG_DIR=/var/lib/qmd/tobi/config/qmd
cd /var/lib/qmd/tobi
qmd collection add /absolute/path/to/documents --name documents
qmd pull
qmd embed
qmd status
exit
```

От root проверьте настройки сервиса и запустите его:

```sh
${EDITOR} /etc/conf.d/qmd-mcp
rc-update add qmd-mcp default
rc-service qmd-mcp start
```

MCP endpoint по умолчанию — `http://127.0.0.1:8181/mcp`.
В новой конфигурации `QMD_EMBED_MODEL` заменяет прежний `QMD_MODEL_PATH`.
При обновлении проверьте изменения CONFIG_PROTECT в `/etc/conf.d/qmd-mcp`;
пакет не перезапускает сервис автоматически. Подробности миграции находятся
в `/usr/share/doc/qmd-mcp-<версия>/README.Gentoo*`.

## Актуальные версии в overlay

Дата в таблице относится к последнему обновлению или проверке указанной
версии по официальным метаданным upstream.

| Пакет | Версия | Проверено |
| --- | --- | --- |
| `dev-util/chatgpt-bin` | `26.1218.51550` | 2026-12-24 |
| `dev-util/codex-bin` | `0.180.0` | 2026-12-24 |
| `dev-util/codex` | `0.174.0` | 2026-12-07 |
| `dev-util/kimi-code-bin` | `2.9.1` | 2026-12-07 |
| `dev-util/kimi-code-desktop-bin` | `1.6.1` | 2026-12-07 |
| `app-misc/zeroclaw` | `0.9.1` | 2026-12-24 |
| `net-im/ktalk` | `3.8.0` | 2026-12-24 |
| `net-im/max` | `26.43.0.85135` | 2026-12-07 |
| `app-misc/agent-lsp` | `0.25.0` | 2026-12-07 |
| `app-misc/qmd`, `app-misc/qmd-mcp` | `2.9.0` | 2026-12-07 |
| `dev-util/sourcecraft-cli` | `0.0.127` | 2026-12-08 |
| `dev-util/github-cli` | `2.106.1` | 2026-12-08 |
| `app-office/holst-bin` | `0.0.7` | 2026-12-24 |
| `app-office/obsidian` | `1.15.1` | 2026-12-08 |
| `net-proxy/sing-box-bin` | `1.14.10-r1` | 2026-12-23 |

QMD и сервис `qmd-mcp` обновляются совместно. Пакет QMD 2.9.0 сохраняет
CPU-бэкенд для `amd64` с glibc; модели и пользовательский индекс не входят
в пакет. Обновление ebuild не перезапускает сервис автоматически.

## Обновление

Чтобы получить новые версии пакетов:

```sh
emaint sync -r bit0rez
emerge --ask --update --deep --newuse @world
```

## Разработка

### Автоматизация обновлений

Для `dev-util/codex-bin` и `dev-util/chatgpt-bin` есть общий инструмент
на Python 3.11+. Используйте системный интерпретатор с доступным `pkgcore`
(зависимость системного `pkgcheck`); установка модулей через pip не требуется:

```sh
python3 scripts/update_packages.py audit codex-bin chatgpt-bin
python3 scripts/update_packages.py prepare codex-bin chatgpt-bin
python3 scripts/update_packages.py verify --state /absolute/task-directory/state.json
```

`audit` только проверяет версии. `prepare` скачивает и проверяет официальные
архивы, добавляет ebuild новых версий и обновляет таблицу README. Он выводит
путь `state.json` во внешнем временном каталоге задачи; его нужно передать
в `verify`. Для собственного каталога используй
`prepare ... --work-dir /absolute/task-directory`.

`verify` создаёт Manifest и metadata cache штатными средствами Portage,
проверяет суммы, синтаксис ebuild, desktop-файлы, зависимости и замечания
`pkgcheck`. Полная диагностика профилей сохраняется в отчёте; блокирующая
проверка зависимостей учитывает поддерживаемые glibc-профили целевых
архитектур, поскольку оба пакета требуют `elibc_glibc`.
Проверки используют текущий checkout и сохраняют исходное
содержимое посторонних кешей, в том числе незакоммиченных.
Нужны системные `git`, Portage (`ebuild`, `egencache`, `portageq`, `emerge`),
`pkgcheck` и `desktop-file-validate`. Доступ к сети требуется для официальных
метаданных и архивов. Инструмент не устанавливает пакеты.

После проверки полного diff можно отдельно создать коммит и отправить его:

```sh
python3 scripts/update_packages.py publish \
  --state /absolute/task-directory/state.json \
  --message "Update Codex CLI and ChatGPT binary packages" --push
```

Без `--push` создаётся только локальный коммит. Публикация допускается только
для проверенного состояния файлов; при ошибке проверки этот этап блокируется.
Каталог задачи с отчётом и резервными копиями сохраняется для диагностики;
после завершения его можно удалить. Не запускай параллельные обновления
или Portage в том же checkout.

Для агента доступен [скилл gentoo-package-update](skills/gentoo-package-update/SKILL.md).
Его можно подключить к личному каталогу скиллов символической ссылкой
из корня checkout:

```sh
mkdir -p "$HOME/.agents/skills"
ln -s "$PWD/skills/gentoo-package-update" "$HOME/.agents/skills/gentoo-package-update"
```

Ссылка использует скрипты этого checkout; копирования одного `SKILL.md`
недостаточно. Глобальное подключение не выполняется автоматически.

Локальные проверки самого инструмента выполняются без сети и установки
пакетов; Git-публикация проверяется на временных локальных репозиториях:

```sh
python3 -B -m unittest discover -s tests -v
```

### Ручное обновление

При добавлении или удалении пакетов обновляйте список пакетов и связанные
инструкции в этом README.

После добавления или обновления ebuild пересоздайте `Manifest` пакета:

```sh
ebuild category/package/package-version.ebuild manifest
```

Оверлей публикует metadata cache в формате `md5-dict`. После изменения ebuild
обновите cache и запустите проверки:

```sh
egencache --repo=bit0rez --update
pkgcheck scan
git diff --check
```

## Лицензии

Каждый пакет распространяется на условиях лицензии соответствующего upstream.
Актуальное значение указано в поле `LICENSE` его ebuild.
