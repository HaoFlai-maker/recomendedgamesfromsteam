import json
import os

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CHARTS_DIR = os.path.join(BASE_DIR, "charts")

with open(os.path.join(BASE_DIR, "data", "games.json"), encoding="utf-8") as file:
    games = json.load(file)

with open(os.path.join(BASE_DIR, "data", "demo.json"), encoding="utf-8") as file:
    demo = json.load(file)

os.makedirs(CHARTS_DIR, exist_ok=True)

# --- 1. Жанры -------------------------------------------------------------
all_genres = []
for game in games:
    all_genres.extend(game["genres"])

genre_counts = pd.Series(all_genres).value_counts().head(10)

plt.figure(figsize=(9, 5))
genre_counts.sort_values().plot(kind="barh", color="#4c78a8")
plt.title("Самые частые жанры в каталоге")
plt.xlabel("Количество игр")
plt.tight_layout()
plt.savefig(os.path.join(CHARTS_DIR, "genres.png"), dpi=130)
plt.close()

# --- 2. Демо-библиотека ---------------------------------------------------
not_played = 0
played = 0
for game in demo["games"]:
    if game["minutes"] == 0:
        not_played += 1
    else:
        played += 1

plt.figure(figsize=(7, 4.5))
plt.bar(["Не запускались", "Запускались"], [not_played, played], color=["#e45756", "#4c78a8"])
plt.title(f"Демо-библиотека: {not_played} из {len(demo['games'])} игр не запускались")
plt.ylabel("Количество игр")
plt.tight_layout()
plt.savefig(os.path.join(CHARTS_DIR, "library.png"), dpi=130)
plt.close()

# --- 3. Рейтинги ----------------------------------------------------------
ratings = pd.Series([game["rating"] for game in games if game["rating"] is not None])
mean_rating = float(np.mean(ratings))

plt.figure(figsize=(8, 4.5))
plt.hist(ratings, bins=10, color="#72b7b2", edgecolor="white")
plt.axvline(mean_rating, color="red", linestyle="--", label=f"Средний рейтинг: {mean_rating:.1f}%")
plt.title("Рейтинги игр каталога")
plt.xlabel("Рейтинг, %")
plt.ylabel("Количество игр")
plt.legend()
plt.tight_layout()
plt.savefig(os.path.join(CHARTS_DIR, "ratings.png"), dpi=130)
plt.close()

print("Игр в каталоге:", len(games))
print("Жанров:", len(set(all_genres)))
print("Кооперативных игр:", sum(1 for game in games if "Кооператив" in game["modes"]))
print("Хоррор:", sum(1 for game in games if "Хоррор" in game["genres"]))
print("Хоррор + кооператив:", sum(1 for game in games if "Хоррор" in game["genres"] and "Кооператив" in game["modes"]))
print("Средний рейтинг:", round(mean_rating, 1))
print("Не запускались в демо-библиотеке:", not_played, "из", len(demo["games"]))
print("Графики сохранены в папку charts")
