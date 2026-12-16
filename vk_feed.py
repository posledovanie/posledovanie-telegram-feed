import json
import re
import requests

from datetime import datetime, timezone
from urllib.parse import urlparse, parse_qs, urlencode, urlunparse


# ==========================================
# НАСТРОЙКИ
# ==========================================

URL = "https://vk.ru/posledovanie"

OUTPUT_FILE = "vk.json"

TARGET_POSTS = 20

PAGE_SIZE = 10

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    )
}


# ==========================================
# ПОДГОТОВКА
# ==========================================

session = requests.Session()
session.headers.update(HEADERS)

decoder = json.JSONDecoder()

found = {}


# ==========================================
# ПОИСК ПУБЛИКАЦИЙ ВО ВСТРОЕННЫХ ДАННЫХ
# ==========================================

def walk(obj):

    if isinstance(obj, dict):

        if (
            obj.get("post_type") == "post"
            and "owner_id" in obj
            and "id" in obj
        ):

            key = (
                obj["owner_id"],
                obj["id"]
            )

            found[key] = obj

        for value in obj.values():
            walk(value)

    elif isinstance(obj, list):

        for value in obj:
            walk(value)


def extract_posts(html):

    before = len(found)

    for match in re.finditer(r"\{", html):

        try:

            data, end = decoder.raw_decode(
                html,
                match.start()
            )

            walk(data)

        except (
            json.JSONDecodeError,
            RecursionError
        ):
            continue

    return len(found) - before


# ==========================================
# ЗАГРУЗКА СТРАНИЦЫ
# ==========================================

def load_page(offset):

    print(f"\nЗагружаем страницу: offset={offset}")

    try:

        response = session.get(
            URL,
            params={"offset": offset} if offset else None,
            timeout=30
        )

        response.raise_for_status()

        new_posts = extract_posts(response.text)

        print("Новых публикаций:", new_posts)
        print("Всего найдено:", len(found))

        return new_posts

    except requests.RequestException as error:

        print("Ошибка загрузки:", error)

        return 0


# ==========================================
# ПОЛУЧЕНИЕ ПУБЛИКАЦИЙ
# ==========================================

print("=" * 45)
print("ФОРМИРОВАНИЕ ЛЕНТЫ ВК")
print("=" * 45)

load_page(0)

offset = PAGE_SIZE

while len(found) < TARGET_POSTS:

    previous_count = len(found)

    new_posts = load_page(offset)

    # Если новых записей нет — прекращаем загрузку

    if new_posts == 0:
        print("\nДополнительные публикации не получены.")
        break

    # Защита от повторной загрузки одной и той же страницы

    if len(found) == previous_count:
        break

    offset += PAGE_SIZE

    if offset > 200:
        break


print("\nВсего найдено публикаций:", len(found))


# ==========================================
# ИЗВЛЕЧЕНИЕ ФОТОГРАФИЙ
# ==========================================

def extract_photo(photo):

    if not isinstance(photo, dict):
        return None

    candidates = []

    sizes = photo.get("sizes", [])

    if isinstance(sizes, list):

        for size in sizes:

            if not isinstance(size, dict):
                continue

            if size.get("url"):

                candidates.append({
                    "url": size["url"],
                    "width": size.get("width", 0),
                    "height": size.get("height", 0),
                    "type": size.get("type", "")
                })

    orig_photo = photo.get("orig_photo")

    if isinstance(orig_photo, dict) and orig_photo.get("url"):

        candidates.append({
            "url": orig_photo["url"],
            "width": orig_photo.get("width", 0),
            "height": orig_photo.get("height", 0),
            "type": orig_photo.get("type", "original")
        })

    if photo.get("url"):

        candidates.append({
            "url": photo["url"],
            "width": photo.get("width", 0),
            "height": photo.get("height", 0),
            "type": photo.get("type", "")
        })

    if not candidates:
        return None

    unique = {}

    for item in candidates:
        unique[item["url"]] = item

    candidates = list(unique.values())

    best = max(
        candidates,
        key=lambda item: (
            item["width"] * item["height"],
            item["width"],
            item["height"]
        )
    )

    return {
        "url": best["url"],
        "width": best["width"],
        "height": best["height"],
        "type": best["type"]
    }


# ==========================================
# ОБРАБОТКА ПУБЛИКАЦИЙ
# ==========================================

posts = []

sorted_posts = sorted(
    found.values(),
    key=lambda p: p.get("date", 0),
    reverse=True
)

for post in sorted_posts[:TARGET_POSTS]:

    owner_id = post.get("owner_id")
    post_id = post.get("id")

    text = post.get("text") or ""

    attachments = post.get("attachments") or []

    photos = []
    attachment_types = []

    for attachment in attachments:

        if not isinstance(attachment, dict):
            continue

        attachment_type = attachment.get("type")

        if attachment_type:
            attachment_types.append(attachment_type)

        if attachment_type == "photo":

            photo = extract_photo(
                attachment.get("photo", {})
            )

            if photo:
                photos.append(photo)

    timestamp = post.get("date", 0)

    try:

        date_iso = datetime.fromtimestamp(
            timestamp,
            timezone.utc
        ).isoformat()

    except (ValueError, TypeError, OSError):

        date_iso = None

    post_url = (
        f"https://vk.ru/wall{owner_id}_{post_id}"
    )

    posts.append({

        "id": post_id,

        "owner_id": owner_id,

        "date": timestamp,

        "date_iso": date_iso,

        "url": post_url,

        "text": text,

        "has_text": bool(text.strip()),

        "photos": photos,

        "photos_count": len(photos),

        "attachment_types": attachment_types

    })


# ==========================================
# ФОРМИРОВАНИЕ JSON
# ==========================================

result = {

    "source": "VK",

    "source_url": URL,

    "updated": datetime.now(
        timezone.utc
    ).isoformat(),

    "posts_count": len(posts),

    "posts": posts

}


with open(
    OUTPUT_FILE,
    "w",
    encoding="utf-8"
) as file:

    json.dump(
        result,
        file,
        ensure_ascii=False,
        indent=2
    )


# ==========================================
# ИТОГОВАЯ ИНФОРМАЦИЯ
# ==========================================

print("\n" + "=" * 45)

print("ФОРМИРОВАНИЕ ЛЕНТЫ ЗАВЕРШЕНО")

print("Публикаций сохранено:", len(posts))

print(
    "Публикаций с текстом:",
    sum(1 for p in posts if p["has_text"])
)

print(
    "Публикаций с фотографиями:",
    sum(1 for p in posts if p["photos_count"] > 0)
)

print(
    "Всего фотографий:",
    sum(p["photos_count"] for p in posts)
)

print("Файл:", OUTPUT_FILE)

print("=" * 45)
