
import os
import json
import requests
from datetime import datetime, timezone

# =========================
# НАСТРОЙКИ
# =========================

VK_TOKEN = os.getenv("VK_TOKEN")
OWNER_ID = -29982701
GROUP_URL = "https://vk.ru/posledovanie"
API_VERSION = "5.293"
TARGET_POSTS = 10

OUTPUT_FILE = "vk.json"


# =========================
# ПОЛУЧЕНИЕ ЗАПИСЕЙ VK
# =========================

def get_wall_posts():

    if not VK_TOKEN:
        raise RuntimeError(
            "Не найден VK_TOKEN. "
            "Проверь секрет в настройках GitHub."
        )

    print("Получаем записи через VK API...")

    response = requests.get(
        "https://api.vk.com/method/wall.get",
        params={
            "owner_id": OWNER_ID,
            "count": TARGET_POSTS,
            "filter": "all",
            "access_token": VK_TOKEN,
            "v": API_VERSION
        },
        timeout=30
    )

    response.raise_for_status()
    data = response.json()

    if "error" in data:
        error = data["error"]
        raise RuntimeError(
            f"Ошибка VK API {error.get('error_code')}: "
            f"{error.get('error_msg')}"
        )

    result = data.get("response")

    if not isinstance(result, dict):
        raise RuntimeError(
            "VK API вернул неожиданный ответ."
        )

    posts = result.get("items", [])

    if not posts:
        raise RuntimeError(
            "VK API не вернул ни одной записи. "
            "Существующий vk.json оставлен без изменений."
        )

    print(f"Получено записей: {len(posts)}")

    return posts


# =========================
# ИЗВЛЕЧЕНИЕ ФОТОГРАФИЙ
# =========================

def get_photo_url(photo):

    sizes = photo.get("sizes", [])

    if sizes:
        best = max(
            sizes,
            key=lambda item: (
                item.get("width", 0) *
                item.get("height", 0)
            )
        )

        return best.get("url")

    orig_photo = photo.get("orig_photo", {})

    if orig_photo.get("url"):
        return orig_photo["url"]

    return photo.get("url")


def extract_attachments(post):

    photos = []
    attachment_types = []

    for attachment in post.get("attachments", []):

        attachment_type = attachment.get("type")

        if attachment_type:
            attachment_types.append(attachment_type)

        if attachment_type == "photo":

            photo = attachment.get("photo", {})
            url = get_photo_url(photo)

            if url:
                photos.append(url)

    return photos, attachment_types


# =========================
# ПОДГОТОВКА ЗАПИСЕЙ
# =========================

def prepare_posts(raw_posts):

    posts = []

    for post in raw_posts:

        post_id = post.get("id")
        owner_id = post.get("owner_id", OWNER_ID)

        if not post_id:
            continue

        timestamp = post.get("date", 0)

        date_iso = (
            datetime.fromtimestamp(
                timestamp,
                tz=timezone.utc
            ).isoformat()
            if timestamp else None
        )

        photos, attachment_types = extract_attachments(post)

        text = post.get("text", "") or ""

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

    if not posts:
        raise RuntimeError(
            "Не удалось подготовить записи VK. "
            "Файл vk.json не будет перезаписан."
        )

    return posts


# =========================
# СОХРАНЕНИЕ JSON
# =========================

def save_feed(posts):

    feed = {
        "source": "VK",
        "source_url": GROUP_URL,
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
            feed,
            file,
            ensure_ascii=False,
            indent=2
        )

    print(
        f"Готово! Сохранено записей: {len(posts)}"
    )


# =========================
# ЗАПУСК
# =========================

def main():

    raw_posts = get_wall_posts()
    posts = prepare_posts(raw_posts)
    save_feed(posts)


if __name__ == "__main__":
    main()
