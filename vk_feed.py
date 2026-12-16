import json
import re
import time
from datetime import datetime, timezone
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


def get_response_html(data):
    found = []

    try:
        parsed = data.json()
        collect_html(parsed, found)
    except Exception:
        found.append(data.text)

    return "\n".join(found)


def largest_image(urls):
    cleaned = []

    for url in urls:
        if not url:
            continue

        url = url.replace("&amp;", "&")

        if url.startswith("//"):
            url = "https:" + url
        elif url.startswith("/"):
            url = urljoin("https://vk.ru", url)

        if url.startswith("http") and url not in cleaned:
            cleaned.append(url)

    return cleaned


def parse_post(element):
    post_id = element.get("data-post-id", "")

    if not post_id:
        match = re.search(r"post-(-?\d+_\d+)", str(element))
        if match:
            post_id = match.group(1)

    if not post_id:
        return None

    match = re.search(r"(-?\d+)_(\d+)", post_id)
    if not match:
        return None

    owner_id = int(match.group(1))
    numeric_id = int(match.group(2))

    text_element = (
        element.select_one(".wall_post_text")
        or element.select_one("[class*='post_text']")
    )

    post_text = text_element.get_text("\n", strip=True) if text_element else ""

    photo_urls = []

    for img in element.select("img"):
        for attr in ("src", "data-src", "data-original", "data-lazy-src"):
            value = img.get(attr)
            if value and "vk" in value:
                photo_urls.append(value)

        srcset = img.get("srcset", "")
        for part in srcset.split(","):
            candidate = part.strip().split(" ")[0]
            if candidate:
                photo_urls.append(candidate)

    photos = largest_image(photo_urls)

    date_value = None
    date_iso = None

    time_element = element.select_one("time[datetime]")
    if time_element:
        date_iso = time_element.get("datetime")

    if not date_iso:
        date_element = element.select_one("[data-date], [data-utime]")
        if date_element:
            date_value = date_element.get("data-date") or date_element.get("data-utime")

    if date_value:
        try:
            timestamp = int(date_value)
            date_iso = datetime.fromtimestamp(
                timestamp, timezone.utc
            ).isoformat()
        except (ValueError, TypeError, OSError):
            pass

    if date_iso:
        try:
            date_timestamp = int(
                datetime.fromisoformat(date_iso.replace("Z", "+00:00")).timestamp()
            )
        except (ValueError, TypeError):
            date_timestamp = 0
    else:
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
            key = post["id"]
            if key not in all_posts:
                all_posts[key] = post
                new_count += 1

        print(
            f"Найдено на странице: {len(posts)}, "
            f"новых: {new_count}, всего: {len(all_posts)}"
        )

        if new_count == 0:
            break

        offset += step
        time.sleep(1)

    if not all_posts:
        raise RuntimeError(
            "Не удалось получить публикации VK. "
            "Существующий vk.json не будет перезаписан."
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


if __name__ == "__main__":
    main()
