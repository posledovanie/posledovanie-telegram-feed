import json
import requests
from bs4 import BeautifulSoup

CHANNEL = "posledovanie"

url = f"https://t.me/s/{CHANNEL}"

headers = {
    "User-Agent": "Mozilla/5.0"
}

response = requests.get(
    url,
    headers=headers,
    timeout=30
)

response.raise_for_status()

soup = BeautifulSoup(
    response.text,
    "lxml"
)

posts = []

all_posts = soup.select(".tgme_widget_message")

print("Всего найдено сообщений:", len(all_posts))

for post in all_posts[:50]:

    text = ""

    text_block = post.select_one(
        ".tgme_widget_message_text"
    )

    if text_block:
        text = text_block.get_text(
            "\n",
            strip=True
        )

    post_url = ""

    date_link = post.select_one(
        ".tgme_widget_message_date"
    )

    if date_link:
        href = date_link.get("href")

        if href:
            post_url = href

    # ИЩЕМ ВСЕ ФОТО В ПОСТЕ

    images = []

    photo_blocks = post.select(
        ".tgme_widget_message_photo_wrap"
    )

    print(
        "Пост:",
        post_url,
        "Фотографий найдено:",
        len(photo_blocks)
    )

    for image_block in photo_blocks:

        style = image_block.get(
            "style",
            ""
        )

if "url(" in style:

    image_url = (
        style.split("url(")[1]
        .split(")")[0]
        .replace('"', '')
        .replace("'", '')
    )

    if image_url.startswith("<a "):

        start = image_url.find('href="')

        if start != -1:

            start += 6

            end = image_url.find('"', start)

            image_url = image_url[start:end]

    images.append(image_url)
            
            print("URL фото:", image_url)

    if not post_url:
        continue

    posts.append({
        "text": text,
        "url": post_url,
        "images": images
    })

with open(
    "telegram.json",
    "w",
    encoding="utf-8"
) as f:

    json.dump(
        posts,
        f,
        ensure_ascii=False,
        indent=2
    )

print(
    f"Сохранено постов: {len(posts)}"
)
