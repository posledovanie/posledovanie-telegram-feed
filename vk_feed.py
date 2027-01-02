
import json
import re
import requests

from datetime import datetime, timezone


# ==========================================
# НАСТРОЙКИ
# ==========================================

URL = "https://vk.ru/posledovanie"

OUTPUT_FILE = "vk.json"

TARGET_POSTS = 10

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    )
}


# ==========================================
# ЗАГРУЗКА СТРАНИЦЫ
# ==========================================

print("Загружаем страницу ВК...")

response = requests.get(
    URL,
    headers=HEADERS,
    timeout=30
)

response.raise_for_status()

html = response.text

print("\n--- API-МЕТОДЫ VK ---")

methods = sorted(set(
    re.findall(r'"method"\s*:\s*"([^"]+)"', html)
))

for method in methods:
    print(method)

print("--- КОНЕЦ СПИСКА ---\n")

print("\n--- ДОПОЛНИТЕЛЬНАЯ ПРОВЕРКА VK ---")

for term in [
    "payload",
    "owner_id",
    "wall-29982701",
    "posledovanie",
    "post_type",
    '"items"',
    '"text"'
]:
    positions = [
        m.start()
        for m in re.finditer(re.escape(term), html, re.IGNORECASE)
    ]

    print(f"\n{term}: найдено {len(positions)}")

    for pos in positions[:2]:
        print(html[max(0, pos - 250):pos + 500])

print("\n--- КОНЕЦ ПРОВЕРКИ ---\n")

print("HTTP статус:", response.status_code)
print("Итоговый адрес:", response.url)
print("Размер страницы:", len(html), "символов")

for marker in [
    "post_type",
    "owner_id",
    "wall",
    "feed",
    "payload",
    "__INITIAL_STATE__"
]:
    print(
        f"Найдено '{marker}':",
        html.count(marker)
    )

print("Начало полученной страницы:")
print(html[:1500])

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


print("Ищем публикации во встроенных данных ВК...")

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


print("Найдено публикаций:", len(found))


# ==========================================
# ИЗВЛЕЧЕНИЕ ФОТОГРАФИЙ
# ==========================================

def extract_photo(photo):

    if not isinstance(photo, dict):
        return None

    candidates = []

    # Основные варианты размеров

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

    # Оригинальная фотография, если присутствует

    orig_photo = photo.get("orig_photo")

    if isinstance(orig_photo, dict) and orig_photo.get("url"):

        candidates.append({
            "url": orig_photo["url"],
            "width": orig_photo.get("width", 0),
            "height": orig_photo.get("height", 0),
            "type": orig_photo.get("type", "original")
        })

    # Иногда URL фотографии находится непосредственно в объекте

    if photo.get("url"):

        candidates.append({
            "url": photo["url"],
            "width": photo.get("width", 0),
            "height": photo.get("height", 0),
            "type": photo.get("type", "")
        })

    if not candidates:
        return None

    # Убираем дубликаты URL

    unique = {}

    for item in candidates:
        unique[item["url"]] = item

    candidates = list(unique.values())

    # Выбираем вариант с максимальным разрешением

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

    # Время публикации

    timestamp = post.get("date", 0)

    try:

        date_iso = datetime.fromtimestamp(
            timestamp,
            timezone.utc
        ).isoformat()

    except (ValueError, TypeError, OSError):

        date_iso = None

    # Ссылка на исходную публикацию

    post_url = (
        f"https://vk.ru/wall{owner_id}_{post_id}"
    )

    posts.append({

        "id": post_id,

        "owner_id": owner_id,

        "date": timestamp,

        "date_iso": date_iso,

        "url": post_url,

        # Текст сохраняем без преобразований:
        # переносы строк и исходная разметка остаются.

        "text": text,

        "has_text": bool(text.strip()),

        # Все фотографии публикации

        "photos": photos,

        "photos_count": len(photos),

        # Типы остальных вложений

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
