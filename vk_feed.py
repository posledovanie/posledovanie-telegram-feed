
import json
import re
import requests

from datetime import datetime, timezone


# ==========================================
# НАСТРОЙКИ
# ==========================================

OWNER_ID = -29982701
TARGET_POSTS = 20

OUTPUT_FILE = "vk.json"
CHANNEL_URL = "https://vk.ru/posledovanie"
API_URL = "https://web.api.vk.ru/method/wall.get"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36"
    ),
    "Content-Type": "application/x-www-form-urlencoded"
}

API_VERSION = "5.291"


# ==========================================
# ИЗВЛЕЧЕНИЕ ФОТОГРАФИЙ
# ==========================================

def extract_photo(photo):

    if not isinstance(photo, dict):
        return None

    candidates = []

    for size in photo.get("sizes", []):

        if isinstance(size, dict) and size.get("url"):

            candidates.append({
                "url": size["url"],
                "width": size.get("width", 0),
                "height": size.get("height", 0),
                "type": size.get("type", "")
            })

    original = photo.get("orig_photo")

    if isinstance(original, dict) and original.get("url"):

        candidates.append({
            "url": original["url"],
            "width": original.get("width", 0),
            "height": original.get("height", 0),
            "type": "original"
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

    unique = {item["url"]: item for item in candidates}

    best = max(
        unique.values(),
        key=lambda item: (
            item["width"] * item["height"],
            item["width"],
            item["height"]
        )
    )

    return best


# ==========================================
# ИЗВЛЕЧЕНИЕ ПУБЛИКАЦИЙ
# ==========================================

def collect_posts(obj, found):

    if isinstance(obj, dict):

        if (
            obj.get("post_type") == "post"
            and obj.get("owner_id") == OWNER_ID
            and obj.get("id")
        ):

            key = (obj["owner_id"], obj["id"])
            found[key] = obj

        for value in obj.values():
            collect_posts(value, found)

    elif isinstance(obj, list):

        for value in obj:
            collect_posts(value, found)


# ==========================================
# ЗАПРОС К ВК БЕЗ ТОКЕНА
# ==========================================

def fetch_page(start_from=None):

    params = {
        "v": API_VERSION,
        "domain": str(OWNER_ID),
        "count": 10,
        "offset": 0,
        "filter": "all",
        "extended": 1
    }

    if start_from:
        params["start_from"] = start_from

    response = requests.post(
        API_URL,
        data=params,
        headers=HEADERS,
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

    return data.get("response", {})


# ==========================================
# ЗАГРУЗКА ПУБЛИКАЦИЙ
# ==========================================

print("=" * 45)
print("ФОРМИРОВАНИЕ ЛЕНТЫ ВК")
print("=" * 45)

found = {}
next_from = None

for page_number in range(5):

    print(f"\nЗагружаем страницу {page_number + 1}...")

    wall = fetch_page(next_from)

    items = wall.get("items", [])

    collect_posts(items, found)

    print("Получено публикаций:", len(items))
    print("Всего найдено:", len(found))

    next_from = wall.get("next_from")

    if len(found) >= TARGET_POSTS:
        break

    if not next_from or not items:
        print("Продолжение публикаций не получено.")
        break


source_posts = sorted(
    found.values(),
    key=lambda post: post.get("date", 0),
    reverse=True
)[:TARGET_POSTS]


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

    posts.append({
        "id": post_id,
        "owner_id": owner_id,
        "date": timestamp,
        "date_iso": date_iso,
        "url": f"https://vk.ru/wall{owner_id}_{post_id}",
        "text": text,
        "has_text": bool(text.strip()),
        "photos": photos,
        "photos_count": len(photos),
        "attachment_types": attachment_types
    })


# ==========================================
# СОХРАНЕНИЕ JSON
# ==========================================

result = {
    "source": "VK",
    "source_url": CHANNEL_URL,
    "updated": datetime.now(timezone.utc).isoformat(),
    "posts_count": len(posts),
    "posts": posts
}

with open(OUTPUT_FILE, "w", encoding="utf-8") as file:

    json.dump(
        result,
        file,
        ensure_ascii=False,
        indent=2
    )


# ==========================================
# ИТОГ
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
