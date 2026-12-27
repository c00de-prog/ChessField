import os
import urllib.request

os.makedirs("assets", exist_ok=True)

host = "raw" + ".githubusercontent.com"
folder = "lichess-org/lila/master/public/piece/cburnett"
base_url = f"https://{host}/{folder}/"

pieces = ["wP", "wN", "wB", "wR", "wQ", "wK", "bP", "bN", "bB", "bR", "bQ", "bK"]

for p in pieces:
    url = f"{base_url}{p}.svg"
    path = f"assets/{p}.svg"
    urllib.request.urlretrieve(url, path)
    print(f"Скачано: {path}")

print("Готово! Все 12 фигур в папке assets.")
