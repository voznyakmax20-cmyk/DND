# ER-диаграмма базы данных DND

База данных PostgreSQL хранит персонажей, прогресс игры, лог бросков кубика и ачивки.

```mermaid
erDiagram
    CHARACTERS ||--|| GAME_PROGRESS : "имеет сохранение"
    CHARACTERS ||--o{ ROLL_LOG : "бросает кубик"
    CHARACTERS ||--o{ CHARACTER_ACHIEVEMENTS : "получает"
    ACHIEVEMENTS ||--o{ CHARACTER_ACHIEVEMENTS : "выдаётся"

    CHARACTERS {
        int id PK
        text hero "персонаж"
        int max_hp
        int max_mp
        int luck
        int hp
        int mp
        timestamp created_at
    }
    GAME_PROGRESS {
        int character_id PK, FK
        int step "0-10"
        text status "in_progress, won, draw, lost"
        jsonb state "инвентарь, счётчики"
        timestamp updated_at
    }
    ROLL_LOG {
        int id PK
        int character_id FK
        int step "1-10"
        int roll "1-21"
        int modifier
        int total "1-21"
        text outcome
        timestamp created_at
    }
    ACHIEVEMENTS {
        text code PK
        text title
        text description
    }
    CHARACTER_ACHIEVEMENTS {
        int character_id PK, FK
        text achievement_code PK, FK
        timestamp earned_at
    }
```

## Сущности

| Таблица | Назначение |
|---------|------------|
| `characters` | Созданный игроком персонаж: имя героя, максимальные и текущие ХП и МП, удача |
| `game_progress` | Сохранение игры: пройденный шаг, статус, инвентарь и счётчики (JSONB) |
| `roll_log` | История бросков кубика d21: что выпало, модификатор, итог и исход |
| `achievements` | Справочник ачивок: код, название, условие получения |
| `character_achievements` | Какие ачивки получил какой персонаж и когда |

## Связи

- `characters` — `game_progress`: один к одному, у персонажа одно сохранение
- `characters` — `roll_log`: один ко многим, у персонажа много бросков
- `characters` — `achievements`: многие ко многим через `character_achievements`

## Статусы игры

| Значение `status` | Смысл |
|-------------------|-------|
| `in_progress` | игра идёт |
| `won` | Яйцо возвращено |
| `draw` | Яйцо треснуло, но деревня жива |
| `lost` | ХП закончились раньше финала |

## Создание базы

```bash
psql -U postgres -c "CREATE DATABASE dnd;"
psql -U postgres -d dnd -f database.sql
```
