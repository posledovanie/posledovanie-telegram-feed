
import json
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
decoder = json.JSONDecoder()

found = {}

def walk(obj):
    if isinstance(obj, dict):
        if (
            obj.get("post_type") == "post"
            and "owner_id" in obj
            and "id" in obj
        ):
            key = (obj["owner_id"], obj["id"])
            found[key] = obj

        for value in obj.values():
            walk(value)

    elif isinstance(obj, list):
        for value in obj:
            walk(value)


print("Ищем публикации во встроенных данных ВК...")

for match in re.finditer(r"\{", html):
    try:
        data, end = decoder.raw_decode(html, match.start())
        walk(data)
    except (json.JSONDecodeError, RecursionError):
        continue


print("\nНАЙДЕНО ПУБЛИКАЦИЙ:", len(found))

for post in sorted(
    found.values(),
    key=lambda p: p.get("date", 0),
    reverse=True
)[:3]:

    print("\n" + "=" * 50)
    print("ПОСТ:", post.get("id"))
    print("КЛЮЧИ ПОСТА:", list(post.keys()))

    for attachment in post.get("attachments", []):
        if attachment.get("type") == "photo":
            photo = attachment.get("photo", {})

            print("\nСТРУКТУРА ФОТО:")
            print(json.dumps(
                photo,
                ensure_ascii=False,
                indent=2
            )[:5000])

print("\nПРОВЕРКА ЗАВЕРШЕНА")

