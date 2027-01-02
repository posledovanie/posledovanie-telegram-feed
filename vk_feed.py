
import asyncio
from playwright.async_api import async_playwright

GROUP_URL = "https://vk.ru/posledovanie"


async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=True,
            args=["--no-sandbox"]
        )

        page = await browser.new_page(
            viewport={"width": 1365, "height": 1000},
            locale="ru-RU"
        )

        print("Открываем страницу VK...")
        await page.goto(
            GROUP_URL,
            wait_until="domcontentloaded",
            timeout=90000
        )

        await page.wait_for_timeout(10000)

        for step in range(8):
            print(f"Прокрутка {step + 1}/8")

            await page.evaluate(
                "window.scrollTo(0, document.body.scrollHeight)"
            )

            await page.wait_for_timeout(3000)

            # Пробуем закрыть окно авторизации
            close_selectors = [
                'button[aria-label="Закрыть"]',
                'button[aria-label="Close"]',
                '[data-testid="modal-close"]',
                '.vkuiModalDismissButton',
                '.Modal__close'
            ]

            for selector in close_selectors:
                try:
                    button = page.locator(selector).first
                    if await button.is_visible(timeout=300):
                        await button.click(timeout=1000)
                        print("Закрыто всплывающее окно.")
                        break
                except Exception:
                    pass

        print("\n========== ДИАГНОСТИКА СТЕНЫ ==========")

        result = await page.evaluate("""() => {
            const found = [];
            const seen = new Set();

            const elements = document.querySelectorAll(
                '[id], [data-post-id], .wall_item, .post'
            );

            for (const el of elements) {
                const id = el.id || '';
                const cls = typeof el.className === 'string'
                    ? el.className
                    : '';

                const text = (el.innerText || '')
                    .replace(/\\s+/g, ' ')
                    .trim();

                const looksLikePost =
                    /post[-_]?-?\\d+_\\d+/.test(id) ||
                    el.hasAttribute('data-post-id') ||
                    /wall_item|post_item|wall_post/i.test(cls);

                if (!looksLikePost || seen.has(el)) continue;
                seen.add(el);

                found.push({
                    id: id,
                    class: cls.substring(0, 250),
                    text: text.substring(0, 500),
                    html: el.outerHTML.substring(0, 1800)
                });
            }

            return {
                title: document.title,
                url: location.href,
                bodyText: (document.body.innerText || '')
                    .replace(/\\s+/g, ' ')
                    .substring(0, 3000),
                candidates: found.slice(0, 20)
            };
        }""")

        print("\nЗаголовок:", result["title"])
        print("Адрес:", result["url"])
        print("\nТекст страницы:")
        print(result["bodyText"])

        print("\nНайдено возможных карточек:")
        print(len(result["candidates"]))

        for index, item in enumerate(result["candidates"], 1):
            print(f"\n--- КАРТОЧКА {index} ---")
            print("ID:", item["id"])
            print("CLASS:", item["class"])
            print("TEXT:", item["text"])
            print("HTML:", item["html"])

        print("\n========== КОНЕЦ ДИАГНОСТИКИ ==========")

        await browser.close()


if __name__ == "__main__":
    asyncio.run(main())
