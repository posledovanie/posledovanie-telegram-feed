
import re
import requests

URL = "https://vk.ru/posledovanie"

headers = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    )
}

response = requests.get(URL, headers=headers, timeout=30)
response.raise_for_status()

html = response.text

print("Размер HTML:", len(html))

patterns = [
    "wall_post",
    "wall-",
    "post_id",
    "post_text",
    "feed_rows",
    "text",
    "date",
]

print("\nПОИСК СЛУЖЕБНЫХ МАРКЕРОВ:")

for pattern in patterns:
    print(pattern, ":", html.count(pattern))

print("\nФРАГМЕНТЫ ВОКРУГ ID ПУБЛИКАЦИЙ:")

ids = list(dict.fromkeys(
    re.findall(r"wall-?\d+_\d+", html)
))

print("Найдено ID:", len(ids))

for post_id in ids[:5]:
    print("\nID:", post_id)

    position = html.find(post_id)

    start = max(0, position - 1000)
    end = min(len(html), position + 2500)

    print(html[start:end])

print("\nПРОВЕРКА ЗАВЕРШЕНА")
