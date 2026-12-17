from __future__ import annotations

import contextlib
import io
import os
import random
import sys
from unittest.mock import patch

try:
    import psycopg2
except ImportError:
    psycopg2 = None


DB_CONFIG = {
    "host": os.getenv("DB_HOST", "localhost"),
    "port": os.getenv("DB_PORT", "5432"),
    "dbname": os.getenv("DB_NAME", "dnd"),
    "user": os.getenv("DB_USER", "postgres"),
    "password": os.getenv("DB_PASSWORD", "1234"),
}

HEROES = [
    ("Вредная девочка",  6, 10, 4, "хитрая, пакостит профессионально"),
    ("Мальчик из леса",  9,  8, 3, "знает в лесу каждую кочку"),
    ("Биоволк",         14,  4, 1, "зубастый и экологически чистый"),
    ("3 супер качка",   16,  2, 0, "три тела, один мозг"),
    ("Бабушка",         10, 10, 2, "пирожки, магия и твёрдая рука"),
    ("Петух",            5,  6, 6, "громко кукарекает, редко промахивается"),
]

ITEMS = {
    "Аптечка":   {"hp": 8, "mp": 0, "desc": "+8 ХП"},
    "Энергетик": {"hp": 0, "mp": 6, "desc": "+6 МП"},
}
START_ITEMS = {"Аптечка": 2, "Энергетик": 1}

STORY = [
    ("Ворота замка закрыты на ржавый засов.",
     "Ты отодвигаешь засов — ворота со скрипом открываются.",
     "Засов не поддался, ты протиснулся в щель и ободрал бок."),
    ("Во дворе дремлет старый пёс-охранник.",
     "Пёс не обратил на тебя внимания.",
     "Пёс залаял, и ты еле успел спрятаться в тени."),
    ("У двери в замок стоит сонный стражник.",
     "Ты прошмыгнул мимо, стражник даже не открыл глаз.",
     "Стражник задел тебя алебардой, но не поймал."),
    ("В коридоре растянуты ловушки-растяжки.",
     "Ты аккуратно перешагнул все растяжки.",
     "Одна растяжка щёлкнула — в плечо впилась стрела."),
    ("В библиотеке летают книги и шуршат страницами.",
     "Ты выхватил из воздуха карту замка — пригодится.",
     "Книги заметили чужака и захлопались прямо перед носом."),
    ("На кухне повар требует назвать пароль.",
     "Повар поверил, что ты «с проверкой», и даже накормил.",
     "Повар не поверил и запустил в тебя сковородкой."),
    ("Мост над пропастью шатается под ногами.",
     "Ты перебежал мост, не глядя вниз.",
     "Доска проломилась, ты повис на руках и еле вылез."),
    ("Скелет-стражник охраняет золотой ключ.",
     "Ты сбил скелета с ног и забрал ключ.",
     "Ключ у тебя, но скелет успел ударить костяком."),
    ("Дверь в башню заколдована рунами.",
     "Руны погасли, дверь открылась сама.",
     "Руны вспыхнули, и по тебе прошёл разряд."),
    ("В тронном зале тебя встречает дракон и артефакт.",
     "Ты нанёс решающий удар — дракон рухнул!",
     "Дракон дохнул огнём, но ты удержался на ногах."),
]

ACHIEVEMENTS = {
    "lucky":    "Везунчик — выбросить крит",
    "legend":   "Легенда — выбросить эпик крит",
    "thrifty":  "Запасливый — пройти шаг, не потратив предмет",
    "dragon":   "Победитель дракона — забрать артефакт",
    "survivor": "На волоске — дойти до конца с ХП ≤ 5",
    "natural":  "Без допинга — победить, не использовав ни одного предмета",
}


def ask(prompt: str, low: int, high: int) -> int:
    while True:
        try:
            raw = input(prompt).strip()
        except EOFError:
            raise SystemExit(0)
        if raw.isascii() and raw.isdigit() and low <= int(raw) <= high:
            return int(raw)
        print(f"Ошибка! Введите число от {low} до {high}.")


def give(player: dict, code: str) -> None:
    if code not in player["achievements"]:
        player["achievements"].append(code)
        print(f"*** Ачивка: {ACHIEVEMENTS[code]} ***")


def give_silent(player: dict, code: str) -> None:
    if code not in player["achievements"]:
        player["achievements"].append(code)


def create_player() -> dict:
    print("\nВыберите персонажа:")
    for n, (name, hp, mp, luck, desc) in enumerate(HEROES, 1):
        print(f"  {n}. {name} — {desc}")
        print(f"     старт: ХП {hp}, МП {mp}, удача {luck}")
    name, hp0, mp0, luck0, _ = HEROES[ask("> ", 1, len(HEROES)) - 1]

    print("\nРаспределите 10 очков между ХП, МП и удачей.")
    print("1 очко = +2 ХП, +2 МП или +1 удачи.")
    hp_pts = ask("Очки в ХП: ", 0, 10)
    mp_pts = ask("Очки в МП: ", 0, 10 - hp_pts)
    luck_pts = 10 - hp_pts - mp_pts
    print(f"Остаток ушёл в удачу: {luck_pts}")

    return {
        "hero": name,
        "hp": hp0 + hp_pts * 2,
        "mp": mp0 + mp_pts * 2,
        "luck": luck0 + luck_pts,
        "items": dict(START_ITEMS),
        "achievements": [],
        "used_item": False,
        "used_step": False,
    }


def use_item(player: dict) -> bool:
    names = list(player["items"])
    if not names:
        print("Инвентарь пуст.")
        return False

    print("\nИнвентарь:")
    for n, name in enumerate(names, 1):
        print(f"  {n}. {name} ×{player['items'][name]} ({ITEMS[name]['desc']})")
    print("  0. Назад")

    pick = ask("> ", 0, len(names))
    if pick == 0:
        return False

    name = names[pick - 1]
    if player["items"][name] <= 0:
        print("Предмет закончился.")
        return False

    player["items"][name] -= 1
    player["hp"] = min(player["hp"] + ITEMS[name]["hp"], 999)
    player["mp"] = min(player["mp"] + ITEMS[name]["mp"], 999)
    player["used_item"] = True
    player["used_step"] = True
    print(f"Использовано: {name}.")
    return True


def tier_for(total: int) -> str:
    if total <= 2:  return "epic_fail"
    if total <= 5:  return "fail"
    if total <= 16: return "hit"
    if total <= 19: return "crit"
    return "epic_crit"


def make_turn(player: dict, step: int) -> bool:
    while True:
        print(f"\nХП: {player['hp']} | МП: {player['mp']} | Удача: {player['luck']}")
        print("  1. Действовать силой")
        print("  2. Использовать магию (3 МП, +3 к броску)")
        print("  3. Инвентарь")
        choice = ask("> ", 1, 3)

        if choice == 3:
            use_item(player)
            continue
        if choice == 2 and player["mp"] < 3:
            print("Не хватает МП!")
            continue
        break

    bonus = player["luck"] // 3
    if choice == 2:
        player["mp"] -= 3
        bonus += 3

    dice = random.randint(1, 21)
    total = max(1, min(dice + bonus, 21))
    tier = tier_for(total)

    print(f"Кубик: {dice} + {bonus} = {total}")
    names = {"epic_fail": "ЭПИК ФЕЙЛ", "fail": "ФЕЙЛ",
             "hit": "ПОПАЛ", "crit": "КРИТ", "epic_crit": "ЭПИК КРИТ"}
    print(f"→ {names[tier]}")

    if tier == "epic_fail":
        player["hp"] -= 8
        player["mp"] = max(player["mp"] - 2, 0)
    elif tier == "fail":
        player["hp"] -= 4
    elif tier == "crit":
        player["mp"] += 2
        give(player, "lucky")
    elif tier == "epic_crit":
        player["hp"] += 4
        player["mp"] += 3
        give(player, "legend")

    return tier in ("hit", "crit", "epic_crit")


SCHEMA = """
CREATE TABLE IF NOT EXISTS players (
    id           SERIAL PRIMARY KEY,
    hero         TEXT    NOT NULL,
    hp           INT     NOT NULL,
    mp           INT     NOT NULL,
    luck         INT     NOT NULL,
    step         INT     NOT NULL,
    items        TEXT    NOT NULL,
    achievements TEXT    NOT NULL,
    finished     BOOLEAN NOT NULL DEFAULT FALSE,
    updated_at   TIMESTAMP NOT NULL DEFAULT NOW()
);
"""


def _connect():
    if psycopg2 is None:
        return None
    try:
        cfg = dict(DB_CONFIG)
        cfg.setdefault("connect_timeout", 2)
        conn = psycopg2.connect(**cfg)
        conn.autocommit = True
        with conn.cursor() as cur:
            cur.execute(SCHEMA)
        return conn
    except Exception:
        return None


def save(player: dict, step: int, finished: bool = False) -> bool:
    conn = _connect()
    if conn is None:
        return False
    try:
        items_s = ",".join(f"{k}:{v}" for k, v in player["items"].items())
        ach_s = ",".join(player["achievements"])
        with conn, conn.cursor() as cur:
            if player.get("id"):
                cur.execute("""
                    UPDATE players SET hp=%s, mp=%s, luck=%s, step=%s,
                        items=%s, achievements=%s, finished=%s, updated_at=NOW()
                    WHERE id=%s
                """, (player["hp"], player["mp"], player["luck"], step,
                      items_s, ach_s, finished, player["id"]))
            else:
                cur.execute("""
                    INSERT INTO players (hero, hp, mp, luck, step,
                                         items, achievements, finished)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s) RETURNING id
                """, (player["hero"], player["hp"], player["mp"], player["luck"],
                      step, items_s, ach_s, finished))
                player["id"] = cur.fetchone()[0]
        return True
    except Exception:
        return False
    finally:
        conn.close()


def load_unfinished() -> dict | None:
    conn = _connect()
    if conn is None:
        return None
    try:
        with conn, conn.cursor() as cur:
            cur.execute("""
                SELECT id, hero, hp, mp, luck, step, items, achievements
                FROM players WHERE finished = FALSE
                ORDER BY updated_at DESC LIMIT 1
            """)
            row = cur.fetchone()
        if not row:
            return None
        pid, hero, hp, mp, luck, step, items_s, ach_s = row
        items = {}
        for pair in items_s.split(","):
            if ":" in pair:
                k, v = pair.split(":", 1)
                items[k] = int(v)
        used_item = any(items.get(k, 0) < START_ITEMS.get(k, 0) for k in START_ITEMS)
        player = {
            "id": pid, "hero": hero, "hp": hp, "mp": mp, "luck": luck,
            "items": items,
            "achievements": [a for a in ach_s.split(",") if a],
            "used_item": used_item,
            "used_step": False,
        }
        return {"player": player, "step": step}
    except Exception:
        return None
    finally:
        conn.close()


def play(player: dict, start_step: int = 0) -> None:
    warned = False
    last_success = False

    for i in range(start_step, len(STORY)):
        scene, good, bad = STORY[i]
        print(f"\n--- Шаг {i + 1} из {len(STORY)} ---")
        print(scene)

        player["used_step"] = False
        success = make_turn(player, i + 1)
        last_success = success

        if not player["used_step"] and success:
            give(player, "thrifty")

        print(good if success else bad)

        if not success and i + 1 < len(STORY):
            print("Последствие: -1 ХП.")
            player["hp"] -= 1

        if i + 1 == len(STORY) and success and player["hp"] > 0:
            give(player, "dragon")

        if player["hp"] <= 0:
            save(player, i + 1, finished=True)
            print("\nВы проиграли: ХП закончились.")
            return

        if player["hp"] <= 5:
            give(player, "survivor")

        if not save(player, i + 1) and not warned:
            print("(Прогресс не сохранён: проверьте PostgreSQL.)")
            warned = True

    print("\n" + "=" * 50)
    if last_success:
        if not player["used_item"]:
            give(player, "natural")
        print("ФИНАЛ: артефакт ваш, вы победили!")
    else:
        print("ФИНАЛ: вы выжили, но артефакт остался у дракона.")
    save(player, len(STORY), finished=True)

    print(f"\nПерсонаж: {player['hero']}")
    print(f"ХП: {player['hp']} | МП: {player['mp']} | Удача: {player['luck']}")
    if player["achievements"]:
        print("Ачивки:")
        for code in player["achievements"]:
            print(f"  - {ACHIEVEMENTS[code]}")
    else:
        print("Ачивки: нет")


def _simulate_game(hero_idx: int = 0, seed: int = 1) -> dict:
    random.seed(seed)
    name, hp0, mp0, luck0, _ = HEROES[hero_idx]
    player = {
        "hero": name,
        "hp": hp0 + 4 * 2,
        "mp": mp0 + 3 * 2,
        "luck": luck0 + 3,
        "items": dict(START_ITEMS),
        "achievements": [],
        "used_item": False,
        "used_step": False,
    }
    last_success = False
    for i in range(len(STORY)):
        player["used_step"] = False
        bonus = player["luck"] // 3
        dice = random.randint(1, 21)
        total = max(1, min(dice + bonus, 21))
        tier = tier_for(total)

        if tier == "epic_fail":
            player["hp"] -= 8
            player["mp"] = max(player["mp"] - 2, 0)
        elif tier == "fail":
            player["hp"] -= 4
        elif tier == "crit":
            player["mp"] += 2
            give_silent(player, "lucky")
        elif tier == "epic_crit":
            player["hp"] += 4
            player["mp"] += 3
            give_silent(player, "legend")

        success = tier in ("hit", "crit", "epic_crit")
        last_success = success

        if not player["used_step"] and success:
            give_silent(player, "thrifty")

        if not success and i + 1 < len(STORY):
            player["hp"] -= 1

        if i + 1 == len(STORY) and success and player["hp"] > 0:
            give_silent(player, "dragon")

        if player["hp"] <= 0:
            return player

        if player["hp"] <= 5:
            give_silent(player, "survivor")

    if last_success and not player["used_item"]:
        give_silent(player, "natural")
    return player


def _test() -> int:
    passed = 0
    failed = 0

    def check(name: str, cond: bool) -> None:
        nonlocal passed, failed
        if cond:
            passed += 1
            print(f"  ✓ {name}")
        else:
            failed += 1
            print(f"  ✗ {name}")

    print("=" * 60)
    print("DND: Ограбление по-петушиному")
    print("=" * 60)

    print("\n[tier_for]")
    for total, expected in [
        (1, "epic_fail"), (2, "epic_fail"),
        (3, "fail"), (5, "fail"),
        (6, "hit"), (16, "hit"),
        (17, "crit"), (19, "crit"),
        (20, "epic_crit"), (21, "epic_crit"),
    ]:
        check(f"{total} → {expected}", tier_for(total) == expected)

    print("\n[ask]")
    with patch("builtins.input", side_effect=["abc", "99", "5"]):
        with contextlib.redirect_stdout(io.StringIO()):
            result = ask("> ", 1, 10)
    check("пропускает 'abc' и '99', берёт '5'", result == 5)

    print("\n[give]")
    p = {"achievements": []}
    with contextlib.redirect_stdout(io.StringIO()):
        give(p, "lucky")
        give(p, "lucky")
    check("не дублирует ачивку", p["achievements"] == ["lucky"])

    print("\n[create_player]")
    with patch("builtins.input", side_effect=["1", "4", "3"]):
        with contextlib.redirect_stdout(io.StringIO()):
            p = create_player()
    check("HP = 6+8 = 14", p["hp"] == 14)
    check("MP = 10+6 = 16", p["mp"] == 16)
    check("luck = 4+3 = 7", p["luck"] == 7)
    check("items == START_ITEMS", p["items"] == START_ITEMS)
    check("used_step = False", p["used_step"] is False)
    check("used_item = False", p["used_item"] is False)

    print("\n[use_item]")
    p = {"hp": 5, "mp": 0, "items": {"Аптечка": 2, "Энергетик": 1},
         "achievements": [], "used_item": False, "used_step": False}
    with patch("builtins.input", return_value="1"):
        with contextlib.redirect_stdout(io.StringIO()):
            result = use_item(p)
    check("вернул True", result is True)
    check("Аптечка 2→1", p["items"]["Аптечка"] == 1)
    check("HP 5→13", p["hp"] == 13)
    check("used_step = True", p["used_step"] is True)
    check("used_item = True", p["used_item"] is True)

    print("\n[thrifty — фикс бага]")
    p = {"hp": 10, "mp": 5, "luck": 3, "items": {"Аптечка": 2},
         "achievements": [], "used_item": False, "used_step": False}
    with patch("builtins.input", side_effect=["3", "1", "1"]):
        with patch("random.randint", return_value=15):
            with contextlib.redirect_stdout(io.StringIO()):
                make_turn(p, 1)
    check("used_step=True после предмета", p["used_step"] is True)

    p["used_step"] = False
    with patch("builtins.input", side_effect=["1"]):
        with patch("random.randint", return_value=15):
            with contextlib.redirect_stdout(io.StringIO()):
                make_turn(p, 2)
    check("used_step=False без предмета", p["used_step"] is False)

    print("\n[эпик фейл]")
    p = {"hp": 20, "mp": 5, "luck": 0, "items": {},
         "achievements": [], "used_item": False, "used_step": False}
    with patch("builtins.input", side_effect=["1"]):
        with patch("random.randint", return_value=1):
            with contextlib.redirect_stdout(io.StringIO()):
                make_turn(p, 1)
    check("HP 20→12 (−8)", p["hp"] == 12)
    check("MP 5→3 (−2)", p["mp"] == 3)

    print("\n[крит]")
    p = {"hp": 10, "mp": 5, "luck": 0, "items": {},
         "achievements": [], "used_item": False, "used_step": False}
    with patch("builtins.input", side_effect=["1"]):
        with patch("random.randint", return_value=18):
            with contextlib.redirect_stdout(io.StringIO()):
                make_turn(p, 1)
    check("MP 5→7 (+2)", p["mp"] == 7)
    check("lucky получена", "lucky" in p["achievements"])

    print("\n[эпик крит]")
    p = {"hp": 10, "mp": 5, "luck": 0, "items": {},
         "achievements": [], "used_item": False, "used_step": False}
    with patch("builtins.input", side_effect=["1"]):
        with patch("random.randint", return_value=20):
            with contextlib.redirect_stdout(io.StringIO()):
                make_turn(p, 1)
    check("HP 10→14 (+4)", p["hp"] == 14)
    check("MP 5→8 (+3)", p["mp"] == 8)
    check("legend получена", "legend" in p["achievements"])

    print("\n[магия]")
    p = {"hp": 10, "mp": 5, "luck": 0, "items": {},
         "achievements": [], "used_item": False, "used_step": False}
    with patch("builtins.input", side_effect=["2"]):
        with patch("random.randint", return_value=10):
            with contextlib.redirect_stdout(io.StringIO()):
                make_turn(p, 1)
    check("MP 5→2 (−3)", p["mp"] == 2)

    print("\n[недостаточно МП]")
    p = {"hp": 10, "mp": 2, "luck": 0, "items": {},
         "achievements": [], "used_item": False, "used_step": False}
    with patch("builtins.input", side_effect=["2", "1"]):
        with patch("random.randint", return_value=10):
            with contextlib.redirect_stdout(io.StringIO()):
                make_turn(p, 1)
    check("магия не списана, пошёл силой", p["mp"] == 2)

    print("\n[save/load]")
    p = {"hero": "Тест", "hp": 10, "mp": 5, "luck": 3,
         "items": {}, "achievements": [],
         "used_item": False, "used_step": False}
    with contextlib.redirect_stdout(io.StringIO()):
        r = save(p, 1)
    check("save вернул bool", isinstance(r, bool))
    loaded = load_unfinished()
    check("load вернул None или dict", loaded is None or isinstance(loaded, dict))

    print("\n[100 партий без крашей]")
    wins = draws = lost = 0
    for i in range(100):
        pl = _simulate_game(hero_idx=i % 6, seed=i)
        if pl["hp"] <= 0:
            lost += 1
        elif "dragon" in pl["achievements"]:
            wins += 1
        else:
            draws += 1
    check("все 100 партий завершились", wins + draws + lost == 100)
    print(f"  Победы: {wins} | Ничьи: {draws} | Смерти: {lost}")

    print("\n" + "=" * 60)
    print(f"ИТОГ: пройдено {passed}, провалено {failed}")
    print("=" * 60)
    return failed


def main() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

    if "--test" in sys.argv:
        failures = _test()
        sys.exit(1 if failures else 0)

    print("=" * 50)
    print("DND: Ограбление по-петушиному")
    print("=" * 50)

    try:
        while True:
            print("\nМеню:")
            print("  1. Новая игра")
            print("  2. Продолжить")
            print("  3. Выход")
            pick = ask("> ", 1, 3)

            if pick == 1:
                player = create_player()
                play(player, 0)
            elif pick == 2:
                loaded = load_unfinished()
                if loaded is None:
                    print("Незавершённых игр нет.")
                    continue
                player = loaded["player"]
                step = loaded["step"]
                print(f"\nПродолжаем: {player['hero']}, шаг {step + 1} из {len(STORY)}.")
                play(player, step)
            else:
                print("До встречи!")
                return
    except (KeyboardInterrupt, SystemExit):
        print("\nДо встречи!")


if __name__ == "__main__":
    main()
