from telethon import TelegramClient

api_id = 12345678
api_hash = "PUT_YOUR_API_HASH_HERE"

client = TelegramClient('session', api_id, api_hash)

async def main():
    channel = await client.get_entity('posledovanie')

    print("Канал найден:")
    print(channel.title)

with client:
    client.loop.run_until_complete(main())
