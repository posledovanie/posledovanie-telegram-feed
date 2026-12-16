
import json
import re
import time
from datetime import datetime, timezone
from html import unescape
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup


OWNER_ID = -29982701
GROUP_URL = "https://vk.ru/posledovanie"
WALL_URL = "https://vk.ru/al_wall.php?act=get_wall"
TARGET_POSTS = 20

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:133.0) "
        "Gecko/20100101 Firefox/133.0"
    ),
    "Referer": GROUP_URL,
    "Origin": "https://vk.ru",
    "X-Requested-With": "XMLHttpRequest",
}

session = requests.Session()
session.headers.update(HEADERS)


def collect_html(value, found):
    if isinstance(value, str):
        if "post-" in value or "_post" in value:
            found.append(value)
    elif isinstance(value, list):
        for item in value:
            collect_html(item, found)
    elif isinstance(value, dict):
        for item in value.values():
            collect_html(item, found)


def get_response_html(response):
    found = []

    try:
        collect_html(response.json(), found)
    except Exception:
        found.append(response.text)

    return "\n".join(found)


def get_best_image(img):
    candidates = []

    for part in img.get("srcset", "").split(","):
        part = part.strip()

        if not part:
            continue

        pieces = part.rsplit(" ", 1)
        url = unescape(pieces[0].strip())

        width = 0
        if len(pieces) == 2:
            match = re.search(r"(\d+)w$", pieces[1])
            if match:
                width = int(match.group(1))

        if url.startswith("//"):
            url = "https:" + url
        elif url.startswith("/"):
            url = urljoin("https://vk.ru", url)

        if url.startswith("http"):
            candidates.append((width, url))

    if candidates:
        candidates.sort(key=lambda item: item[0], reverse=True)
        return candidates[0][1]

    src = unescape(img.get("src", "")).replace("&amp;", "&")

    if src.startswith("//"):
        src = "https:" + src
    elif src.startswith("/"):
        src = urljoin("https://vk.ru", src)

    return src if src.startswith("http") else None


def parse_post(element):
    post_id = element.get("data-post-id", "")

    if not post_id:
        inner = element.select_one("[data-post-id]")
        if inner:
            post_id = inner.get("data-post-id", "")

    if not post_id:
        match = re.search(r"post-(-?\d+_\d+)", str(element))
        if match:
            post_id = match.group(1)

    match = re.search(r"(-?\d+)_(\d+)", post_id)

    if not match:
        return None

    owner_id = int(match.group(1))
    numeric_id = int(match.group(2))

    # Текст: проверяем несколько возможных вариантов разметки VK
    text_element = (
        element.select_one(".vkit-0wZYbU")
        or element.select_one(".wall_post_text")
        or element.select_one(".wall_text")
        or element.select_one("[id^='text-']")
    )

    post_text = (
        text_element.get_text("\n", strip=True)
        if text_element else ""
    )
    post_text = re.sub(r"\n{3,}", "\n\n", post_text).strip()

    # Основные фотографии
    photos = []

    image_elements = element.select(
        "img[data-vkit-primary-attachment-image='true']"
    )

    for img in image_elements:
        image_url = get_best_image(img)
        if image_url and image_url not in photos:
            photos.append(image_url)

    # Дата
    date_timestamp = 0
    date_iso = None

    time_element = element.select_one("time[datetime]")

    if time_element:
        date_iso = time_element.get("datetime")

    if not date_iso:
        date_element = element.select_one("[data-utime], [data-date]")

        if date_element:
            date_value = (
                date_element.get("data-utime")
                or date_element.get("data-date")
            )

            try:
                date_timestamp = int(date_value)
                date_iso = datetime.fromtimestamp(
                    date_timestamp, timezone.utc
                ).isoformat()
            except (ValueError, TypeError, OSError):
                pass

    if date_iso:
        try:
            date_timestamp = int(
                datetime.fromisoformat(
                    date_iso.replace("Z", "+00:00")
                ).timestamp()
            )
        except (ValueError, TypeError):
            date_timestamp = 0

    return {
        "id": numeric_id,
        "owner_id": owner_id,
        "date": date_timestamp,
        "date_iso": date_iso,
        "url": f"https://vk.ru/wall{owner_id}_{numeric_id}",
        "text": post_text,
        "has_text": bool(post_text),
        "photos": photos,
        "photos_count": len(photos),
        "attachment_types": ["photo"] if photos else [],
    }


def extract_posts(html):
    soup = BeautifulSoup(html, "html.parser")
    elements = soup.select("div._post, div[id^='post-']")

    if elements:
        first = elements[0]
        content = first.select_one(".PostContentContainer")

        print("\n--- ДИАГНОСТИКА ПОСТА ---")

        if content:
            # Убираем технические данные, занимающие большую часть HTML
            for tag in content.find_all(True):
                tag.attrs.pop("data-exec", None)

            print("Внутренние классы:")
            for tag in content.find_all(True):
                classes = tag.get("class")
                if classes:
                    print(" ", " ".join(classes))

            print("\nТекст внутри PostContentContainer:")
            print(content.get_text("\n", strip=True)[:5000])

            print("\nНайденные изображения:")
            images = content.select("img")

            print("Всего img:", len(images))

            for img in images[:15]:
                print(
                    "class =", img.get("class"),
                    "| primary =", img.get("data-vkit-primary-attachment-image"),
                    "| src =", (img.get("src") or "")[:300],
                    "| srcset =", (img.get("srcset") or "")[:500]
                )
        else:
            print("PostContentContainer не найден.")

        print("--- КОНЕЦ ДИАГНОСТИКИ ---\n")

    posts = []

    for element in elements:
        post = parse_post(element)

        if post and post["owner_id"] == OWNER_ID:
            posts.append(post)

    return posts


def get_wall_page(offset):
    data = {
        "act": "get_wall",
        "al": "1",
        "fixed": "",
        "offset": str(offset),
        "onlyCache": "false",
        "owner_id": str(OWNER_ID),
        "type": "own",
        "wall_start_from": str(offset),
    }

    response = session.post(
        WALL_URL,
        data=data,
        timeout=30,
    )
    response.raise_for_status()

    return get_response_html(response)


def main():
    all_posts = {}
    offset = 0
    step = 10

    print("Получаем записи VK...")

    while len(all_posts) < TARGET_POSTS:
        print(f"Запрашиваем offset={offset}...")

        html = get_wall_page(offset)

        if not html.strip():
            print("Сервер вернул пустой ответ.")
            break

        posts = extract_posts(html)
        new_count = 0

        for post in posts:
            if post["id"] not in all_posts:
                all_posts[post["id"]] = post
                new_count += 1

        print(
            f"Найдено: {len(posts)}, "
            f"новых: {new_count}, всего: {len(all_posts)}"
        )

        if new_count == 0:
            break

        offset += step
        time.sleep(1)

    if not all_posts:
        raise RuntimeError(
            "Не удалось получить публикации VK. "
            "Существующий vk.json не перезаписан."
        )

    result_posts = sorted(
        all_posts.values(),
        key=lambda item: item["date"],
        reverse=True,
    )[:TARGET_POSTS]

    result = {
        "source": "VK",
        "source_url": GROUP_URL,
        "updated": datetime.now(timezone.utc).isoformat(),
        "posts_count": len(result_posts),
        "posts": result_posts,
    }

    with open("vk.json", "w", encoding="utf-8") as file:
        json.dump(result, file, ensure_ascii=False, indent=2)

    print(f"Готово. Сохранено публикаций: {len(result_posts)}")
    print(
        "Публикаций с текстом:",
        sum(1 for post in result_posts if post["has_text"])
    )
    print(
        "Публикаций с фотографиями:",
        sum(1 for post in result_posts if post["photos_count"])
    )


if __name__ == "__main__":
    main()
