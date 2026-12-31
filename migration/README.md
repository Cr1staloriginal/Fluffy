# Fluffy — production на discord.py и Components V2

Корневой `main.py` запускает эту реализацию. Все 30 активных расширений загружаются из `migration/cogs/`. Каталог `cogs/` содержит прежние disnake-модули и временно оставлен для регрессионной проверки; production их не загружает.

## Архитектура

- `main.py` — единственная production-точка входа.
- `migration/main.py` — проверка конфигурации, инициализация SQLite и запуск.
- `migration/bot.py` — discord.py-клиент, intents, ограничение на Fluffy Town и загрузка расширений.
- `migration/components.py` — общие LayoutView-панели и преобразование Embed в Components V2.
- `migration/log_dispatcher.py` — отправка журналов через Components V2.
- `migration/cogs/` — 30 активных расширений на discord.py.

## Зависимости и запуск

Production-зависимости находятся в корневом `requirements.txt`. Установка и запуск:

```bash
python -m pip install -r requirements.txt
python main.py
```

`disnake` не требуется для production. CI устанавливает его отдельно только для проверки архивных модулей и старых регрессионных тестов.

## Components V2

Интерактивные панели используют `discord.ui.LayoutView`, `Container`, `TextDisplay`, `Separator`, `ActionRow`, кнопки, селекты и модальные окна discord.py. V2-панель отправляется через `view=`, без одновременного использования `embed=` или `content=` в том же сообщении.

## Проверки

CI проверяет синтаксис, тесты, импорт и загрузку всех 30 расширений, а также наличие application-команд. Эти проверки не заменяют тестирование Gateway, голосового соединения, прав ролей, внешних API и интерактивных сценариев на отдельном тестовом Discord-сервере. Не запускай две версии на одном токене одновременно.
