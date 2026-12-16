
import json
import requests

from datetime import datetime, timezone


# ==========================================
# НАСТРОЙКИ
# ==========================================

# ID сообщества Последование
OWNER_ID = -29982701

# Количество последних публикаций
TARGET_POSTS = 20

OUTPUT_FILE = "vk.json"

# Публичный идентификатор приложения
# Это не пользовательский токен и не секретный ключ
CLIENT_ID = "6287487"

API_VERSION = "5.199"

API_URL = "https://api.vk.com/method/wall.get"


# ==========================================
# ЗАГРУЗКА ПУБЛИКАЦИЙ
# ==========================================

print("=" * 45)
print("ФОРМИРОВАНИЕ ЛЕНТЫ ВК")
print("=" * 45)

print("\nЗапрашиваем публикации через публичный интерфейс ВК...")

response = requests.get(
    API_URL,
    params={
        "owner_id": OWNER_ID,
        "count": TARGET_POSTS,
        "offset": 0,
        "filter": "owner",
        "extended": 0,
        "v": API_VERSION,
        "client_id": CLIENT_ID
    },
    headers={
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36"
        )
    },
    timeout=30
)

response.raise_for_status()

data = response.json()

if "error" in data:

    error = data["error"]

    raise RuntimeError(
        "ВК вернул ошибку: "
        + str(error.get("error_code"))
        + " — "
        + error.get("error_msg", "Неизвестная ошибка")
    )

wall = data.get("response", {})

source_posts = wall.get("items", [])

print("Всего публикаций получено:", len(source_posts))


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

for post in source_posts:

    owner_id = post.get("owner_id", OWNER_ID)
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

    "source_url": "https://vk.ru/posledovanie",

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
