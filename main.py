from __future__ import annotations

import json
import os
import random
import sys
from dataclasses import asdict, dataclass, field
from typing import NamedTuple

try:
    import psycopg2
    from psycopg2.extras import Json
except ImportError:
    psycopg2 = None
    Json = None


DB_CONFIG = {
    "host": os.getenv("DB_HOST", "localhost"),
    "port": os.getenv("DB_PORT", "5432"),
    "dbname": os.getenv("DB_NAME", "dnd"),
    "user": os.getenv("DB_USER", "postgres"),
    "password": os.getenv("DB_PASSWORD", "postgres"),
}

DICE_SIDES = 21
STAT_POOL = 10
HP_PER_POINT = 2
MP_PER_POINT = 2
LUCK_PER_POINT = 1
LUCK_DIVISOR = 3


CHARACTERS = [
    {"name": "Вредная девочка", "hp": 8, "mp": 8, "luck": 3,
     "desc": "хитрая, пакостит профессионально"},
    {"name": "Мальчик из леса", "hp": 10, "mp": 6, "luck": 3,
     "desc": "знает в лесу каждую кочку"},
    {"name": "Биоволк", "hp": 14, "mp": 4, "luck": 1,
     "desc": "зубастый и экологически чистый"},
    {"name": "3 супер качка", "hp": 18, "mp": 1, "luck": 0,
     "desc": "три тела, один мозг"},
    {"name": "Бабушка", "hp": 9, "mp": 8, "luck": 2,
     "desc": "пирожки, магия и твёрдая рука"},
    {"name": "Петух", "hp": 7, "mp": 5, "luck": 5,
     "desc": "громко кукарекает, редко промахивается"},
]

ITEMS = {
    "Зелье бодрости": {"hp": 6, "mp": 0, "roll": 0, "desc": "+6 ХП"},
    "Кубок маны": {"hp": 0, "mp": 5, "roll": 0, "desc": "+5 МП"},
    "Пирожок": {"hp": 4, "mp": 2, "roll": 0, "desc": "+4 ХП, +2 МП"},
    "Лапка удачи": {"hp": 0, "mp": 0, "roll": 3, "desc": "+3 к следующему броску"},
}
START_INVENTORY = ["Пирожок"]

ACHIEVEMENTS = {
    "lucky": ("Везунчик", "Выбросить эпик крит"),
    "epic_loser": ("Король провалов", "Выбросить эпик фейл"),
    "crit_master": ("Мастер критов", "Получить 3 крита или эпик крита"),
    "mage": ("Волшебник", "Потратить 6 МП и больше на заклинания"),
    "collector": ("Барахольщик", "Найти 3 предмета"),
    "daredevil": ("Рисковый", "Выбрать 4 самых рискованных действия"),
    "survivor": ("На волоске", "Дойти до конца, имея 3 ХП или меньше"),
    "unbreakable": ("Несокрушимый", "Победить, сохранив 70% ХП и больше"),
    "natural": ("Без допинга", "Победить, не использовав ни одного предмета"),
    "hero": ("Спаситель Ёлкино", "Вернуть Золотое Яйцо в деревню"),
}


TIER_NAMES = {
    "epic_fail": "ЭПИК ФЕЙЛ",
    "fail": "ФЕЙЛ",
    "hit": "ПОПАЛ",
    "crit": "КРИТ (удача!)",
    "epic_crit": "ЭПИК КРИТ",
}
TIER_FLAVOR = {
    "epic_fail": "Всё пошло настолько не так, что кубик покраснел от стыда.",
    "fail": "Не повезло.",
    "hit": "Получилось.",
    "crit": "Отлично! Удача на твоей стороне.",
    "epic_crit": "Невероятно! Об этом броске будут слагать легенды.",
}
GOOD_TIERS = ("hit", "crit", "epic_crit")
MOMENTUM = {"epic_fail": -2, "fail": -1, "hit": 0, "crit": 1, "epic_crit": 2}
TRANSITIONS = {
    "epic_fail": "Ты ещё не отошёл от провала, и удача отвернулась (-2 к броску на этом шаге).",
    "fail": "Настроение подпорчено прошлой неудачей (-1 к броску на этом шаге).",
    "hit": "",
    "crit": "Ты воодушевлён недавним успехом (+1 к броску на этом шаге).",
    "epic_crit": "Тебя переполняет вдохновение (+2 к броску на этом шаге).",
}


def tier_for(total: int) -> str:
    if total <= 2:
        return "epic_fail"
    if total <= 5:
        return "fail"
    if total <= 16:
        return "hit"
    if total <= 19:
        return "crit"
    return "epic_crit"


class Choice(NamedTuple):
    text: str
    bonus: int
    risk: int
    mp: int
    ok: str
    bad: str


STEPS = [
    {
        "title": "Деревня Ёлкино",
        "intro": ("Утро в Ёлкино началось с воплей: с алтаря пропало Золотое Яйцо, "
                  "главный оберег деревни. Следы ботинок 46-го размера ведут к Тёмному лесу. "
                  "Кто-то должен это исправить. Похоже, это ты."),
        "choices": [
            Choice("Внимательно осмотреть алтарь", 2, 1, 0,
                   "Под алтарём лежит квитанция: «Принято на хранение. К. Б.». Отличная зацепка!",
                   "Ты резко выпрямился и ударился головой о подсвечник."),
            Choice("Допросить сонного старосту", 0, 2, 0,
                   "Староста проболтался: вор шёл на север и ругал налоги.",
                   "Староста оскорбился подозрениями и огрел тебя половником."),
            Choice("Рвануть по следам без раздумий", -2, 3, 0,
                   "Ты вылетел из деревни, как пробка из бутылки, и сэкономил кучу времени.",
                   "Ты споткнулся о собственный шнурок на глазах у всей деревни."),
        ],
        "loot": None,
    },
    {
        "title": "Опушка Тёмного леса",
        "intro": "Дорогу преграждает Пень-вымогатель: «Проход платный. Тариф — три шишки, без сдачи».",
        "choices": [
            Choice("Поторговаться", 0, 2, 0,
                   "Пень сбавил цену до двух шишек и подмигнул сучком.",
                   "Пень оскорбился на слово «скидка» и хлопнул тебя веткой."),
            Choice("Припугнуть: «Я знаю, где пилорама!»", -1, 3, 0,
                   "Пень побледнел до самой коры и пропустил тебя бесплатно.",
                   "Пень оказался ветераном лесозаготовок и ничуть не испугался."),
            Choice("Тихо обойти по кустам", 2, 1, 0,
                   "Ты прошмыгнул мимо, и Пень даже не повернул кору.",
                   "Кусты оказались колючими и очень обидчивыми."),
        ],
        "loot": ("Зелье бодрости", ("crit", "epic_crit")),
    },
    {
        "title": "Грибная чаща",
        "intro": ("Из-под листвы поднимаются Грибы-Гипнотизёры. Их шляпки крутятся, "
                  "а голоса шепчут: «Ты хочешь спать... очень хочешь спать...»"),
        "choices": [
            Choice("Зажмуриться и идти напролом", 0, 2, 0,
                   "Ты прошёл сквозь чащу с закрытыми глазами и ни во что не врезался. Почти.",
                   "Ты споткнулся и сел прямо на самый ехидный гриб."),
            Choice("Громко петь, чтобы не уснуть", -1, 2, 0,
                   "Грибы схватились за шляпки: пение их доконало.",
                   "Ты начал зевать на втором куплете и чуть не уснул."),
            Choice("Заклинание «Громкий Чих»", 5, 1, 2,
                   "Волна чиха разметала гипнотизёров, как кегли.",
                   "Чих вышел слабым, и грибы вежливо сказали «будьте здоровы»."),
        ],
        "loot": ("Пирожок", ("crit", "epic_crit")),
    },
    {
        "title": "Болото",
        "intro": ("На кочке сидит Кикимора-риелтор: «Болото с видом на камыш! "
                  "Ипотека всего на 300 лет, первый взнос — одна лягушка!»"),
        "choices": [
            Choice("Вежливо отказаться", 1, 1, 0,
                   "Кикимора вздохнула и сама показала сухую тропинку.",
                   "Кикимора не приняла отказ и забросала тебя тиной."),
            Choice("Прыгать по кочкам", 0, 2, 0,
                   "Ты перескакал болото не хуже кузнечика.",
                   "Кочка оказалась не кочкой, и ты теперь по пояс в тине."),
            Choice("Заклинание «Мост из лягушек»", 5, 1, 2,
                   "Лягушки выстроились мостиком и даже квакнули «удачи».",
                   "Лягушки устроили забастовку и потребовали профсоюз."),
        ],
        "loot": None,
    },
    {
        "title": "Избушка на курьих ножках",
        "intro": "У избушки торгует с лотка Баба-Яга: «Всё свежее, местами ещё живое!»",
        "choices": [
            Choice("Купить пирожки за честную цену", 2, 1, 0,
                   "Яга сунула лишний пирожок и шепнула: «Кощей засел в замке, у ворот гуси».",
                   "Пирожок оказался с сюрпризом, и ты минуту не мог говорить."),
            Choice("Выменять что-нибудь полезное", 0, 2, 0,
                   "Ты выторговал полезную вещицу за три анекдота.",
                   "Яга не оценила юмор и прогнала тебя помелом."),
            Choice("Стащить с прилавка", -3, 3, 0,
                   "Ловкость рук, и никакого мошенничества! Яга даже не заметила.",
                   "Метла Яги догнала тебя быстрее, чем ты думал."),
        ],
        "loot": ("Зелье бодрости", ("hit", "crit", "epic_crit")),
    },
    {
        "title": "Горный перевал",
        "intro": ("На перевале стоят два Тролля-вышибалы: «Фейс-контроль! "
                  "Вход только в приличном виде и без камней за пазухой»."),
        "choices": [
            Choice("Привести себя в порядок", 1, 1, 0,
                   "Ты причесался и стряхнул пыль, тролли одобрительно закивали.",
                   "Причёска не помогла, и тролли дали тебе символический подзатыльник."),
            Choice("Пройти с уверенным видом", 0, 2, 0,
                   "Уверенность творит чудеса: тролли расступились сами.",
                   "Тролли раскусили блеф и вежливо, но больно выставили тебя за линию."),
            Choice("Заклинание «Иллюзия VIP-пропуска»", 6, 1, 3,
                   "Тролли поклонились сияющему пропуску и придержали тебе дверь.",
                   "Пропуск мигнул и превратился в чек из магазина. Тролли недовольны."),
        ],
        "loot": ("Кубок маны", ("crit", "epic_crit")),
    },
    {
        "title": "Пещера Эха",
        "intro": ("В пещере живёт вредное Эхо. Оно передразнивает и подсказывает неверную дорогу: "
                  "«Налево! Нет, направо! Нет, стоп!»"),
        "choices": [
            Choice("Молча идти на ощупь", 2, 1, 0,
                   "Без подсказок Эха ты вышел прямо к выходу.",
                   "Ты нащупал стену, потом сталактит, потом ещё один сталактит."),
            Choice("Перекричать Эхо", -1, 3, 0,
                   "Ты рявкнул так, что Эхо замолчало до конца недели.",
                   "Эхо вернуло твой крик с процентами, и в ушах теперь звенит."),
            Choice("Задавать вопросы и сверять ответы", 0, 2, 0,
                   "Эхо запуталось в собственных показаниях и выдало верную дорогу.",
                   "Эхо ответило твоим же голосом: «А сам-то как думаешь?»"),
        ],
        "loot": ("Лапка удачи", ("crit", "epic_crit")),
    },
    {
        "title": "Ворота замка",
        "intro": "Перед замком Кощея стоят три Гуся-охранника с табличкой «Гуси не кусаются. Обычно».",
        "choices": [
            Choice("Подкупить хлебом", 1, 1, 0,
                   "Гуси принялись делить хлеб и забыли про тебя.",
                   "Хлеб закончился раньше, чем интерес гусей к твоим пальцам."),
            Choice("Пройти боком вдоль стены", 0, 2, 0,
                   "Ты скользнул вдоль стены тихо, как тень.",
                   "Гусь щипнул тебя за самое неприятное место."),
            Choice("Заклинание «Сон-трава»", 5, 1, 2,
                   "Гуси зевнули, свернули шеи в калач и захрапели.",
                   "Трава сработала на тебя: ты чуть не уснул вместо гусей."),
        ],
        "loot": None,
    },
    {
        "title": "Тронный зал",
        "intro": ("Кощей Бессмертный считает на счётах: «Яйцо — основное средство, "
                  "мне нужно для отчётности. Не мешай, у меня налоговый период!»"),
        "choices": [
            Choice("Договориться по-хорошему", 1, 1, 0,
                   "Кощей согласился обсудить условия и немного расслабился.",
                   "Кощей потребовал справку о справках и вывел тебя из равновесия."),
            Choice("Запутать вопросами про НДС", 0, 2, 0,
                   "Кощей завис над счётами и перестал следить за тобой.",
                   "Кощей оказался сильнее в НДС и выписал тебе штраф."),
            Choice("Незаметно подобраться к Яйцу", -2, 3, 0,
                   "Ты на цыпочках добрался до подушки с Яйцом.",
                   "Под ногой скрипнула половица, и Кощей обернулся."),
        ],
        "loot": None,
    },
    {
        "title": "Решающий бой",
        "intro": ("Кощей теряет терпение, швыряет счёты и встаёт во весь рост: «Яйцо моё по закону!» "
                  "Всё решит последний бросок кубика."),
        "choices": [
            Choice("Атаковать со всей силы", -1, 3, 0,
                   "Твой удар попал точно в цель, и Кощей пошатнулся.",
                   "Кощей увернулся, а ты промахнулся мимо всего зала."),
            Choice("Применить хитрый приём", 1, 2, 0,
                   "Хитрость сработала: Кощей запутался в собственной мантии.",
                   "Кощей разгадал приём и ответил контрприёмом."),
            Choice("Заклинание «Налоговая проверка»", 6, 1, 4,
                   "Кощей побелел: «Только не проверка!», и выронил Яйцо.",
                   "Проверка закончилась, но Кощей предъявил все документы."),
        ],
        "loot": None,
    },
]

ENDINGS = {
    "triumph": ("ТРИУМФ! Ты вернул Золотое Яйцо в Ёлкино. Деревня несёт тебя на руках, "
                "староста плачет от счастья, а Кощей лично просит прощения и закрывает "
                "налоговый период."),
    "won": ("ПОБЕДА! Ты вернул Золотое Яйцо в Ёлкино. Деревня празднует, "
            "а Кощей оформляет Яйцо как «утерянное»."),
    "draw": ("НИЧЬЯ. В схватке Яйцо треснуло, а Кощей сбежал. Деревня съела Яйцо на завтрак: "
             "яичница получилась золотая, но оберега больше нет."),
    "lost": ("ПОРАЖЕНИЕ. Силы покинули тебя на полпути. "
             "Ёлкино так и не узнало, что случилось с Золотым Яйцом."),
}


def new_counters() -> dict:
    return {"crits": 0, "epic_crits": 0, "epic_fails": 0, "mp_spent": 0,
            "items_found": 0, "items_used": 0, "bold_picks": 0}


@dataclass
class GameState:
    hero: str
    max_hp: int
    max_mp: int
    luck: int
    hp: int
    mp: int
    step: int = 0
    momentum: int = 0
    last_tier: str = ""
    status: str = "in_progress"
    inventory: list = field(default_factory=list)
    counters: dict = field(default_factory=new_counters)
    achievements: list = field(default_factory=list)
    character_id: int | None = None

    def to_json(self) -> dict:
        data = asdict(self)
        data.pop("character_id")
        return data

    @classmethod
    def from_json(cls, character_id: int, data: dict) -> "GameState":
        return cls(character_id=character_id, **data)


SCHEMA = """
CREATE TABLE IF NOT EXISTS characters (
    id         SERIAL PRIMARY KEY,
    hero       TEXT      NOT NULL,
    max_hp     INT       NOT NULL,
    max_mp     INT       NOT NULL,
    luck       INT       NOT NULL,
    hp         INT       NOT NULL,
    mp         INT       NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE TABLE IF NOT EXISTS game_progress (
    character_id INT PRIMARY KEY REFERENCES characters(id) ON DELETE CASCADE,
    step         INT       NOT NULL,
    status       TEXT      NOT NULL,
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
    step         INT  NOT NULL,
    roll         INT  NOT NULL,
    modifier     INT  NOT NULL,
    total        INT  NOT NULL,
    outcome      TEXT NOT NULL,
    created_at   TIMESTAMP NOT NULL DEFAULT NOW()
);
"""


class Database:
    def __init__(self, config: dict):
        if psycopg2 is None:
            raise RuntimeError("Не установлен драйвер PostgreSQL. Выполни: pip install psycopg2-binary")
        self.conn = psycopg2.connect(**config)
        self.conn.autocommit = True

    def _run(self, sql: str, params=None, fetch: bool = False):
        with self.conn.cursor() as cur:
            cur.execute(sql, params)
            return cur.fetchall() if fetch else None

    def init_schema(self) -> None:
        self._run(SCHEMA)
        for code, (title, desc) in ACHIEVEMENTS.items():
            self._run(
                "INSERT INTO achievements (code, title, description) VALUES (%s, %s, %s) "
                "ON CONFLICT (code) DO UPDATE SET title = EXCLUDED.title, "
                "description = EXCLUDED.description",
                (code, title, desc),
            )

    def create_character(self, s: GameState) -> int:
        rows = self._run(
            "INSERT INTO characters (hero, max_hp, max_mp, luck, hp, mp) "
            "VALUES (%s, %s, %s, %s, %s, %s) RETURNING id",
            (s.hero, s.max_hp, s.max_mp, s.luck, s.hp, s.mp),
            fetch=True,
        )
        return rows[0][0]

    def save_progress(self, s: GameState) -> None:
        self._run("UPDATE characters SET hp = %s, mp = %s WHERE id = %s",
                  (s.hp, s.mp, s.character_id))
        self._run(
            "INSERT INTO game_progress (character_id, step, status, state) "
            "VALUES (%s, %s, %s, %s) "
            "ON CONFLICT (character_id) DO UPDATE SET step = EXCLUDED.step, "
            "status = EXCLUDED.status, state = EXCLUDED.state, updated_at = NOW()",
            (s.character_id, s.step, s.status, Json(s.to_json())),
        )

    def log_roll(self, character_id: int, step: int, roll: int,
                 modifier: int, total: int, outcome: str) -> None:
        self._run(
            "INSERT INTO roll_log (character_id, step, roll, modifier, total, outcome) "
            "VALUES (%s, %s, %s, %s, %s, %s)",
            (character_id, step, roll, modifier, total, outcome),
        )

    def add_achievement(self, character_id: int, code: str) -> None:
        self._run(
            "INSERT INTO character_achievements (character_id, achievement_code) "
            "VALUES (%s, %s) ON CONFLICT DO NOTHING",
            (character_id, code),
        )

    def load_unfinished(self) -> GameState | None:
        rows = self._run(
            "SELECT character_id, state FROM game_progress "
            "WHERE status = 'in_progress' ORDER BY updated_at DESC LIMIT 1",
            fetch=True,
        )
        if not rows:
            return None
        character_id, state = rows[0]
        if isinstance(state, str):
            state = json.loads(state)
        return GameState.from_json(character_id, state)

    def close(self) -> None:
        self.conn.close()


def ask_choice(prompt: str, valid: set[int]) -> int:
    allowed = ", ".join(str(n) for n in sorted(valid))
    while True:
        raw = input(f"{prompt} > ").strip()
        if raw.isascii() and raw.isdigit() and int(raw) in valid:
            return int(raw)
        print(f"Ошибка: введи цифру из списка ({allowed}).")


def print_status(s: GameState) -> None:
    print(f"\n[{s.hero}] ХП {s.hp}/{s.max_hp} | МП {s.mp}/{s.max_mp} | "
          f"Удача {s.luck} (мод. {s.luck // LUCK_DIVISOR:+d}) | Предметов: {len(s.inventory)}")


def setup_console() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def choose_hero() -> dict:
    print("\nВыбери персонажа:")
    for i, h in enumerate(CHARACTERS, 1):
        print(f"  {i}) {h['name']} — {h['desc']} "
              f"(старт: ХП {h['hp']}, МП {h['mp']}, удача {h['luck']})")
    return CHARACTERS[ask_choice("Твой выбор", set(range(1, len(CHARACTERS) + 1))) - 1]


def distribute_points() -> tuple[int, int, int]:
    while True:
        print(f"\nРаспредели {STAT_POOL} очков между ХП, МП и удачей.")
        print(f"(1 очко = +{HP_PER_POINT} ХП, +{MP_PER_POINT} МП или +{LUCK_PER_POINT} удачи)")
        hp = ask_choice(f"Сколько очков в ХП (0-{STAT_POOL})", set(range(0, STAT_POOL + 1)))
        left = STAT_POOL - hp
        mp = 0
        if left:
            mp = ask_choice(f"Сколько очков в МП (0-{left})", set(range(0, left + 1)))
        luck = left - mp
        print(f"Итого: ХП +{hp}, МП +{mp}, Удача +{luck}")
        print("  1) Подтвердить\n  2) Распределить заново")
        if ask_choice("Твой выбор", {1, 2}) == 1:
            return hp, mp, luck


def create_new_game(db: Database) -> GameState:
    hero = choose_hero()
    hp_pts, mp_pts, luck_pts = distribute_points()
    max_hp = hero["hp"] + hp_pts * HP_PER_POINT
    max_mp = hero["mp"] + mp_pts * MP_PER_POINT
    luck = hero["luck"] + luck_pts * LUCK_PER_POINT
    s = GameState(hero=hero["name"], max_hp=max_hp, max_mp=max_mp, luck=luck,
                  hp=max_hp, mp=max_mp, inventory=list(START_INVENTORY))
    s.character_id = db.create_character(s)
    db.save_progress(s)
    print(f"\nГотово! {s.hero}: ХП {s.hp}, МП {s.mp}, удача {s.luck}. В кармане: "
          f"{', '.join(s.inventory)}.")
    return s


def change_hp(s: GameState, delta: int) -> int:
    new = max(0, min(s.max_hp, s.hp + delta))
    actual, s.hp = new - s.hp, new
    return actual


def change_mp(s: GameState, delta: int) -> int:
    new = max(0, min(s.max_mp, s.mp + delta))
    actual, s.mp = new - s.mp, new
    return actual


def use_item(s: GameState, name: str) -> str:
    item = ITEMS[name]
    s.inventory.remove(name)
    s.counters["items_used"] += 1
    change_hp(s, item["hp"])
    change_mp(s, item["mp"])
    s.momentum += item["roll"]
    return f"Использовано: {name} ({item['desc']})."


def open_inventory(db: Database, s: GameState) -> None:
    while True:
        if not s.inventory:
            print("\nИнвентарь пуст.")
            return
        print("\nИнвентарь:")
        for i, name in enumerate(s.inventory, 1):
            print(f"  {i}) {name} ({ITEMS[name]['desc']})")
        print("  0) Назад")
        pick = ask_choice("Использовать предмет", set(range(0, len(s.inventory) + 1)))
        if pick == 0:
            return
        print(use_item(s, s.inventory[pick - 1]))
        db.save_progress(s)
        print_status(s)


def roll_dice(s: GameState, bonus: int) -> tuple[int, int, int, int]:
    roll = random.randint(1, DICE_SIDES)
    luck_mod = s.luck // LUCK_DIVISOR
    modifier = luck_mod + bonus + s.momentum
    total = max(1, min(DICE_SIDES, roll + modifier))
    return roll, modifier, total, luck_mod


def apply_outcome(s: GameState, tier: str, risk: int) -> list[str]:
    notes = []
    if tier == "epic_fail":
        hp = change_hp(s, -risk * 3)
        mp = change_mp(s, -1)
        notes += [f"{hp} ХП"] if hp else []
        notes += [f"{mp} МП"] if mp else []
    elif tier == "fail":
        hp = change_hp(s, -risk * 2)
        notes += [f"{hp} ХП"] if hp else []
    elif tier == "crit":
        hp = change_hp(s, 2)
        notes += [f"+{hp} ХП"] if hp else []
    elif tier == "epic_crit":
        hp = change_hp(s, 4)
        mp = change_mp(s, 2)
        notes += [f"+{hp} ХП"] if hp else []
        notes += [f"+{mp} МП"] if mp else []
    return notes


def check_achievements(s: GameState) -> list[str]:
    c = s.counters
    finished = s.status in ("won", "draw")
    conditions = {
        "lucky": c["epic_crits"] >= 1,
        "epic_loser": c["epic_fails"] >= 1,
        "crit_master": c["crits"] + c["epic_crits"] >= 3,
        "mage": c["mp_spent"] >= 6,
        "collector": c["items_found"] >= 3,
        "daredevil": c["bold_picks"] >= 4,
        "survivor": finished and s.hp <= 3,
        "unbreakable": s.status == "won" and s.hp * 100 >= s.max_hp * 70,
        "natural": s.status == "won" and c["items_used"] == 0,
        "hero": s.status == "won",
    }
    new = [code for code, ok in conditions.items() if ok and code not in s.achievements]
    s.achievements += new
    return new


def play_step(db: Database, s: GameState) -> None:
    step = STEPS[s.step]
    print("\n" + "=" * 60)
    print(f"Шаг {s.step + 1} из {len(STEPS)}: {step['title']}")
    print("=" * 60)
    if TRANSITIONS.get(s.last_tier):
        print(TRANSITIONS[s.last_tier])
    print(step["intro"])

    choices = step["choices"]
    inv_num = len(choices) + 1
    while True:
        print_status(s)
        print("\nЧто делаешь?")
        for i, ch in enumerate(choices, 1):
            cost = f" [МП: {ch.mp}]" if ch.mp else ""
            print(f"  {i}) {ch.text}{cost}")
        print(f"  {inv_num}) Открыть инвентарь")
        pick = ask_choice("Твой выбор", set(range(1, inv_num + 1)))
        if pick == inv_num:
            open_inventory(db, s)
            continue
        choice = choices[pick - 1]
        if choice.mp > s.mp:
            print(f"Ошибка: не хватает МП (нужно {choice.mp}, у тебя {s.mp}). Выбери другое.")
            continue
        break

    if choice.mp:
        change_mp(s, -choice.mp)
        s.counters["mp_spent"] += choice.mp
    if choice.risk == 3:
        s.counters["bold_picks"] += 1

    print(f"\nТы выбрал: {choice.text}")
    ask_choice("Бросить кубик d21? (1 - бросить)", {1})
    roll, modifier, total, luck_mod = roll_dice(s, choice.bonus)
    tier = tier_for(total)
    print(f"Выпало: {roll}. Модификатор: {modifier:+d} "
          f"(удача {luck_mod:+d}, действие {choice.bonus:+d}, настрой {s.momentum:+d}). "
          f"Итог: {total}")
    print(f"Результат: {TIER_NAMES[tier]}")
    print(choice.ok if tier in GOOD_TIERS else choice.bad)
    print(TIER_FLAVOR[tier])

    notes = apply_outcome(s, tier, choice.risk)
    if notes:
        print("Последствия: " + ", ".join(notes))

    loot = step["loot"]
    if loot and tier in loot[1]:
        s.inventory.append(loot[0])
        s.counters["items_found"] += 1
        print(f"Ты нашёл предмет: {loot[0]} ({ITEMS[loot[0]]['desc']}).")

    if tier == "crit":
        s.counters["crits"] += 1
    elif tier == "epic_crit":
        s.counters["epic_crits"] += 1
    elif tier == "epic_fail":
        s.counters["epic_fails"] += 1

    db.log_roll(s.character_id, s.step + 1, roll, modifier, total, tier)

    s.step += 1
    s.last_tier = tier
    s.momentum = MOMENTUM[tier]
    if s.hp <= 0:
        s.status = "lost"
    elif s.step >= len(STEPS):
        s.status = "won" if tier in GOOD_TIERS else "draw"

    for code in check_achievements(s):
        db.add_achievement(s.character_id, code)
        title, desc = ACHIEVEMENTS[code]
        print(f"\n*** Ачивка получена: «{title}» ({desc}) ***")
    db.save_progress(s)


def show_finale(s: GameState) -> None:
    key = s.status
    if s.status == "won" and s.last_tier in ("crit", "epic_crit"):
        key = "triumph"
    print("\n" + "#" * 60)
    print("ФИНАЛ")
    print("#" * 60)
    print(ENDINGS[key])

    c = s.counters
    print("\nИтог:")
    print(f"  Персонаж: {s.hero}")
    print(f"  Пройдено шагов: {s.step} из {len(STEPS)}")
    print(f"  ХП: {s.hp}/{s.max_hp}, МП: {s.mp}/{s.max_mp}")
    print(f"  Критов: {c['crits'] + c['epic_crits']}, фейлов: {c['epic_fails']} эпических")
    print(f"  Предметов найдено: {c['items_found']}, использовано: {c['items_used']}")

    print(f"\nАчивки ({len(s.achievements)} из {len(ACHIEVEMENTS)}):")
    if s.achievements:
        for code in s.achievements:
            title, desc = ACHIEVEMENTS[code]
            print(f"  - {title}: {desc}")
    else:
        print("  пока нет, попробуй ещё раз!")


def play(db: Database, s: GameState) -> None:
    while s.status == "in_progress":
        play_step(db, s)
    show_finale(s)


def main() -> None:
    setup_console()
    try:
        db = Database(DB_CONFIG)
        db.init_schema()
    except Exception as e:
        print("Не удалось подключиться к PostgreSQL.")
        print("Проверь, что сервер запущен, база создана, а параметры DB_* верны.")
        try:
            print(f"Подробности: {e}")
        except Exception:
            print(f"Тип ошибки: {type(e).__name__}")
        sys.exit(1)

    print("=" * 60)
    print("DND: Золотое Яйцо")
    print("=" * 60)
    try:
        while True:
            print("\nГлавное меню:")
            print("  1) Новая игра")
            print("  2) Продолжить сохранённую игру")
            print("  3) Выход")
            pick = ask_choice("Твой выбор", {1, 2, 3})
            if pick == 1:
                play(db, create_new_game(db))
            elif pick == 2:
                s = db.load_unfinished()
                if s is None:
                    print("Сохранённых игр пока нет.")
                    continue
                print(f"\nПродолжаем: {s.hero}, пройдено шагов: {s.step} из {len(STEPS)}.")
                play(db, s)
            else:
                break
    except (KeyboardInterrupt, EOFError):
        print("\nИгра прервана. Прогресс сохранён после каждого шага.")
    finally:
        db.close()
    print("До встречи!")


if __name__ == "__main__":
    main()
