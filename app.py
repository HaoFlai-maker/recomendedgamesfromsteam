import json
import os
import re
import sqlite3
from datetime import datetime

import requests
from dotenv import load_dotenv
from flask import Flask, flash, redirect, render_template, request, session, url_for

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"))

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY", "game-match-secret")

STEAM_API_KEY = os.getenv("STEAM_API_KEY", "")
DB_PATH = os.path.join(BASE_DIR, "game_match.db")

with open(os.path.join(BASE_DIR, "data", "games.json"), encoding="utf-8") as file:
    GAMES = json.load(file)

with open(os.path.join(BASE_DIR, "data", "demo.json"), encoding="utf-8") as file:
    DEMO = json.load(file)

GENRES = [
    "Экшен", "Приключение", "Хоррор", "RPG", "Инди", "Симулятор",
    "Стратегия", "Головоломка", "Выживание", "Платформер", "Шутер",
    "Гонки", "Спорт", "MMO", "Казуальная", "Визуальная новелла",
    "Рогалик", "Метроидвания", "Файтинг",
]

MODES = [
    "Для одного игрока", "Кооператив", "Онлайн", "PvP", "Локально",
]

TAGS = [
    "Атмосферная", "Сюжетная", "Хардкорная", "Расслабляющая", "Смешная",
    "Исследование", "Строительство", "Открытый мир", "Пиксельная графика",
    "Фэнтези", "Научная фантастика", "Детектив", "Стелс", "Зомби", "Космос",
]


def init_db():
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS libraries (
            steam_id TEXT PRIMARY KEY,
            name TEXT,
            avatar TEXT,
            owned TEXT,
            owned_total INTEGER,
            updated_at TEXT
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS searches (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            steam_id TEXT,
            genre TEXT,
            mode TEXT,
            tag TEXT,
            top_game TEXT,
            created_at TEXT
        )
        """
    )
    conn.commit()
    conn.close()


def save_library(steam_id, name, avatar, owned, owned_total):
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        """
        INSERT OR REPLACE INTO libraries
        (steam_id, name, avatar, owned, owned_total, updated_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            steam_id,
            name,
            avatar,
            json.dumps(owned),
            owned_total,
            datetime.now().strftime("%d.%m.%Y %H:%M"),
        ),
    )
    conn.commit()
    conn.close()


def get_library(steam_id):
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    row = conn.execute(
        "SELECT * FROM libraries WHERE steam_id = ?", (steam_id,)
    ).fetchone()
    conn.close()

    if row is None:
        return None

    library = dict(row)
    library["owned"] = json.loads(library["owned"])
    return library


def save_search(steam_id, genre, mode, tag, top_game):
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        """
        INSERT INTO searches (steam_id, genre, mode, tag, top_game, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            steam_id,
            genre,
            mode,
            tag,
            top_game,
            datetime.now().strftime("%d.%m.%Y %H:%M"),
        ),
    )
    conn.commit()
    conn.close()


def get_history(steam_id):
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        """
        SELECT * FROM searches
        WHERE steam_id = ?
        ORDER BY id DESC
        LIMIT 5
        """,
        (steam_id,),
    ).fetchall()
    conn.close()
    return [dict(row) for row in rows]


init_db()


def parse_steam_id(text):
    """Достаёт SteamID64 из ссылки или из строки цифр."""
    text = text.strip()
    match = re.search(r"/profiles/(\d{17})", text)
    if match:
        return match.group(1)
    if len(text) == 17 and text.isdigit():
        return text
    return None


def get_steam_library(steam_id):
    """Возвращает профиль и список appid из библиотеки Steam."""
    if not STEAM_API_KEY:
        return None, "В файле .env не указан STEAM_API_KEY."

    try:
        response = requests.get(
            "https://api.steampowered.com/ISteamUser/GetPlayerSummaries/v2/",
            params={"key": STEAM_API_KEY, "steamids": steam_id},
            timeout=15,
        )
        data = response.json()
        players = data["response"]["players"]
        if not players:
            return None, "Профиль с таким Steam ID не найден."

        player = players[0]
        if player.get("communityvisibilitystate") != 3:
            return None, "Профиль закрыт. Откройте список игр в настройках приватности Steam."

        response = requests.get(
            "https://api.steampowered.com/IPlayerService/GetOwnedGames/v1/",
            params={
                "key": STEAM_API_KEY,
                "steamid": steam_id,
                "include_appinfo": 1,
                "include_played_free_games": 1,
            },
            timeout=15,
        )
        data = response.json()
        owned_games = data.get("response", {}).get("games", [])
        if not owned_games:
            return None, "В библиотеке нет игр или она скрыта."

        owned_ids = [game["appid"] for game in owned_games]
        our_ids = {game["appid"] for game in GAMES}
        known_ids = [appid for appid in owned_ids if appid in our_ids]

        profile = {
            "name": player.get("personaname", "Steam"),
            "avatar": player.get("avatarfull"),
            "steam_id": steam_id,
        }
        return {
            "profile": profile,
            "owned": known_ids,
            "owned_total": len(owned_ids),
        }, None
    except requests.RequestException:
        return None, "Steam не ответил. Проверьте интернет и попробуйте ещё раз."
    except (KeyError, TypeError, ValueError):
        return None, "Не получилось разобрать ответ Steam."


def find_games(genre, mode, tag, owned):
    """Ищет игры по выбранным параметрам. Сначала проверяет библиотеку."""
    selected = []
    if genre:
        selected.append((genre, "genres"))
    if mode:
        selected.append((mode, "modes"))
    if tag:
        selected.append((tag, "tags"))

    if not selected:
        return None

    owned = set(owned)
    matches = []

    for game in GAMES:
        matched = []
        for value, field in selected:
            if value in game.get(field, []):
                matched.append(value)
        if matched:
            matches.append({
                "game": game,
                "score": len(matched),
                "matched": matched,
                "owned": game["appid"] in owned,
            })

    if not matches:
        return None

    # Сначала больше совпадений, потом свои игры, потом рейтинг.
    matches.sort(
        key=lambda item: (
            -item["score"],
            not item["owned"],
            -(item["game"].get("rating") or 0),
        )
    )

    best_score = matches[0]["score"]
    best = [item for item in matches if item["score"] == best_score]
    owned_best = [item for item in best if item["owned"]]

    # Если самая подходящая игра уже есть в библиотеке, берём её.
    top = owned_best[0] if owned_best else best[0]
    others = [item for item in matches if item is not top][:6]

    return {
        "top": top,
        "others": others,
        "selected": [value for value, field in selected],
        "selected_count": len(selected),
        "total": len(matches),
    }


@app.route("/")
def index():
    profile = session.get("profile")
    owned_count = 0
    owned_total = 0
    history = []

    if profile:
        library = get_library(profile["steam_id"])
        if library is None:
            session.clear()
            profile = None
        else:
            owned_count = len(library["owned"])
            owned_total = library["owned_total"]
            history = get_history(profile["steam_id"])

    return render_template(
        "index.html",
        profile=profile,
        owned_count=owned_count,
        owned_total=owned_total,
        history=history,
        genres=GENRES,
        modes=MODES,
        tags=TAGS,
        game_count=len(GAMES),
        has_key=bool(STEAM_API_KEY),
    )


@app.route("/connect", methods=["POST"])
def connect():
    steam_id = parse_steam_id(request.form.get("steam_input", ""))

    if not steam_id:
        flash("Введите SteamID64 из 17 цифр или ссылку вида steamcommunity.com/profiles/...")
        return redirect(url_for("index"))

    data, error = get_steam_library(steam_id)
    if error:
        flash(error)
        return redirect(url_for("index"))

    profile = data["profile"]
    save_library(
        profile["steam_id"],
        profile["name"],
        profile["avatar"],
        data["owned"],
        data["owned_total"],
    )
    session["profile"] = profile
    flash(
        f"Библиотека «{profile['name']}» подключена. "
        f"В каталоге нашлось {len(data['owned'])} игр из {data['owned_total']}."
    )
    return redirect(url_for("index"))


@app.route("/demo")
def demo():
    demo_ids = [game["appid"] for game in DEMO["games"]]
    profile = {"name": DEMO["name"], "avatar": DEMO["avatar"], "steam_id": "demo"}
    save_library("demo", DEMO["name"], DEMO["avatar"], demo_ids, len(demo_ids))
    session["profile"] = profile
    flash(f"Открыта демо-библиотека: {len(demo_ids)} игр.")
    return redirect(url_for("index"))


@app.route("/logout")
def logout():
    session.clear()
    flash("Библиотека отключена.")
    return redirect(url_for("index"))


@app.route("/result")
def result():
    profile = session.get("profile")
    if not profile:
        flash("Сначала подключите Steam ID или откройте демо-библиотеку.")
        return redirect(url_for("index"))

    library = get_library(profile["steam_id"])
    if library is None:
        session.clear()
        flash("Библиотека не найдена. Подключите Steam ID заново.")
        return redirect(url_for("index"))

    genre = request.args.get("genre", "")
    mode = request.args.get("mode", "")
    tag = request.args.get("tag", "")

    if not genre and not mode and not tag:
        flash("Выберите хотя бы один параметр: жанр, режим или настроение.")
        return redirect(url_for("index"))

    found = find_games(genre, mode, tag, library["owned"])
    if not found:
        flash("Ничего не нашлось. Попробуйте выбрать другие параметры.")
        return redirect(url_for("index"))

    save_search(
        profile["steam_id"],
        genre,
        mode,
        tag,
        found["top"]["game"]["name"],
    )
    return render_template("result.html", result=found, profile=profile)


if __name__ == "__main__":
    app.run(debug=True)
