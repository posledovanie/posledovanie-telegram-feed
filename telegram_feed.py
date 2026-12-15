import json
import requests
from bs4 import BeautifulSoup

CHANNEL = "posledovanie"

url = f"https://t.me/s/{CHANNEL}"

headers = {
    "User-Agent": "Mozilla/5.0"
}

response = requests.get(url, headers=headers, timeout=30)
response.raise_for_status()

soup = BeautifulSoup(response.text, "lxml")

posts = []

for post in soup.select(".tgme_widget_message")[:20]:

    # Текст поста
    text = ""

    text_block = post.select_one(".tgme_widget_message_text")

    if text_block:
        text = text_block.get_text("\n", strip=True)

    # Ссылка на пост
    post_url = ""

    date_link = post.select_one(".tgme_widget_message_date")

    if date_link:
        href = date_link.get("href")
        if href:
            post_url = href

    # Изображение
    image_url = ""

    image_block = post.select_one(
        ".tgme_widget_message_photo_wrap"
    )

    if image_block:
        style = image_block.get("style", "")

        if "background-image:url('" in style:
            image_url = (
                style.split("background-image:url('")[1]
                .split("')")[0]
            )

    # Пропускаем полностью пустые записи
    if not text and not image_url:
        continue

    posts.append(
        {
            "text": text,
            "url": post_url,
            "image": image_url
        }
    )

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

print(f"Saved {len(posts)} posts")
