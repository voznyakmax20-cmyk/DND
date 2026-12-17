CREATE TABLE IF NOT EXISTS characters (
    id         SERIAL PRIMARY KEY,
    hero       TEXT      NOT NULL,
    max_hp     INT       NOT NULL CHECK (max_hp > 0),
    max_mp     INT       NOT NULL CHECK (max_mp >= 0),
    luck       INT       NOT NULL CHECK (luck >= 0),
    hp         INT       NOT NULL CHECK (hp >= 0),
    mp         INT       NOT NULL CHECK (mp >= 0),
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    CHECK (hp <= max_hp),
    CHECK (mp <= max_mp)
);
CREATE TABLE IF NOT EXISTS game_progress (
    character_id INT PRIMARY KEY REFERENCES characters(id) ON DELETE CASCADE,
    step         INT       NOT NULL CHECK (step BETWEEN 0 AND 10),
    status       TEXT      NOT NULL CHECK (status IN ('in_progress', 'won', 'draw', 'lost')),
    state        JSONB     NOT NULL,
    updated_at   TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE TABLE IF NOT EXISTS achievements (
    code        TEXT PRIMARY KEY,
    title       TEXT NOT NULL,
    description TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS character_achievements (
    character_id     INT  NOT NULL REFERENCES characters(id) ON DELETE CASCADE,
    achievement_code TEXT NOT NULL REFERENCES achievements(code),
    earned_at        TIMESTAMP NOT NULL DEFAULT NOW(),
    PRIMARY KEY (character_id, achievement_code)
);
CREATE TABLE IF NOT EXISTS roll_log (
    id           SERIAL PRIMARY KEY,
    character_id INT  NOT NULL REFERENCES characters(id) ON DELETE CASCADE,
    step         INT  NOT NULL CHECK (step BETWEEN 1 AND 10),
    roll         INT  NOT NULL CHECK (roll BETWEEN 1 AND 21),
    modifier     INT  NOT NULL,
    total        INT  NOT NULL CHECK (total BETWEEN 1 AND 21),
    outcome      TEXT NOT NULL CHECK (outcome IN ('epic_fail', 'fail', 'hit', 'crit', 'epic_crit')),
    created_at   TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_roll_log_character ON roll_log (character_id);

INSERT INTO achievements (code, title, description) VALUES
    ('lucky', 'Везунчик', 'Выбросить эпик крит'),
    ('epic_loser', 'Король провалов', 'Выбросить эпик фейл'),
    ('crit_master', 'Мастер критов', 'Получить 3 крита или эпик крита'),
    ('mage', 'Волшебник', 'Потратить 6 МП и больше на заклинания'),
    ('collector', 'Барахольщик', 'Найти 3 предмета'),
    ('daredevil', 'Рисковый', 'Выбрать 4 самых рискованных действия'),
    ('survivor', 'На волоске', 'Дойти до конца, имея 3 ХП или меньше'),
    ('unbreakable', 'Несокрушимый', 'Победить, сохранив 70% ХП и больше'),
    ('natural', 'Без допинга', 'Победить, не использовав ни одного предмета'),
    ('hero', 'Спаситель Ёлкино', 'Вернуть Золотое Яйцо в деревню')
ON CONFLICT (code) DO UPDATE SET title = EXCLUDED.title, description = EXCLUDED.description;
