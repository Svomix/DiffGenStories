import argparse
import asyncio
from datetime import datetime
import getpass
import json
import sys
from urllib.parse import urlencode

import requests
import websockets
from websockets.exceptions import ConnectionClosed, InvalidStatus


def authenticate(api_url: str, login: str, password: str) -> str:
    url = f"{api_url.rstrip('/')}/users/login"
    response = requests.post(
        url,
        json={"login": login, "password": password},
        timeout=15,
    )
    if response.status_code != 200:
        raise RuntimeError(
            f"Ошибка авторизации ({response.status_code}): {response.text}"
        )
    data = response.json()
    token = data.get("access_token")
    if not token:
        raise RuntimeError("API не вернул access_token")
    return token


def format_notification(raw_message: str, api_url: str) -> str:
    now = datetime.now().strftime("%H:%M:%S")
    try:
        data = json.loads(raw_message)
    except json.JSONDecodeError:
        return f"[{now}] RAW: {raw_message}"

    event_type = data.get("event_type", "unknown")
    message = data.get("message", "")
    lines = [
        "=" * 60,
        f"[{now}] Событие: {event_type}",
    ]
    if message:
        lines.append(f"  Сообщение : {message}")
    if data.get("story_id"):
        lines.append(f"  История   : {data['story_id']}")
    if data.get("scene_id"):
        seq = f" (№{data['seq_num']})" if data.get("seq_num") is not None else ""
        lines.append(f"  Сцена     : {data['scene_id']}{seq}")
    if data.get("status"):
        lines.append(f"  Статус    : {data['status']}")
    if data.get("generation_time_ms") is not None:
        lines.append(f"  Время CV  : {data['generation_time_ms']} мс")
    if data.get("image_url"):
        full_url = f"{api_url.rstrip('/')}{data['image_url']}"
        lines.append(f"  Картинка  : {full_url}")
    if data.get("role"):
        lines.append(f"  Роль      : {data['role']}")
    lines.append("=" * 60)
    return "\n".join(lines)


async def listen_notifications(ws_url: str, token: str, api_url: str) -> None:
    separator = "&" if "?" in ws_url else "?"
    full_ws_url = f"{ws_url}{separator}{urlencode({'token': token})}"

    while True:
        try:
            print(f"Подключение к WebSocket-серверу: {ws_url} ...")
            async with websockets.connect(full_ws_url, ping_interval=20, ping_timeout=20) as ws:
                print("Соединение установлено. Ожидание уведомлений (Ctrl+C для выхода)...\n")
                async for raw_message in ws:
                    print(format_notification(raw_message, api_url))
        except InvalidStatus as e:
            status_code = getattr(getattr(e, "response", None), "status_code", None)
            if status_code in (401, 403):
                print(
                    f"Доступ запрещён сервером (HTTP {status_code}): "
                    "проверьте JWT токен и попробуйте войти заново."
                )
                return
            print(f"Сервер отклонил WebSocket handshake (HTTP {status_code}). Повтор через 3 сек...")
            await asyncio.sleep(3)
        except ConnectionClosed as e:
            close_code = getattr(getattr(e, "rcvd", None), "code", None)
            close_reason = getattr(getattr(e, "rcvd", None), "reason", "")
            if close_code == 1008:
                print(f"Доступ запрещён сервером (код 1008): {close_reason}")
                return
            print(
                f"WebSocket-соединение закрыто (код={close_code}, причина='{close_reason}'). "
                "Переподключение через 3 сек..."
            )
            await asyncio.sleep(3)
        except OSError as e:
            print(f"Не удалось подключиться к Notification Service ({e}). Повтор через 3 сек...")
            await asyncio.sleep(3)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Консольный WebSocket-клиент для получения уведомлений DiffGenStories"
    )
    parser.add_argument(
        "--api-url",
        default="http://127.0.0.1:8000",
        help="Базовый URL API Service (по умолчанию http://127.0.0.1:8000)",
    )
    parser.add_argument(
        "--ws-url",
        default="ws://127.0.0.1:8001/ws/notifications",
        help="URL WebSocket-эндпоинта Notification Service",
    )
    parser.add_argument("--token", default=None, help="Готовый JWT токен (если передан, логин не требуется)")
    parser.add_argument("--login", default=None, help="Username или email для входа через API")
    parser.add_argument("--password", default=None, help="Пароль для входа через API")
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    token = args.token
    if not token:
        login = args.login or input("Логин (username или email): ").strip()
        password = args.password or getpass.getpass("Пароль: ")
        try:
            token = authenticate(args.api_url, login, password)
            print("Авторизация успешна, JWT токен получен.")
        except Exception as e:
            print(f"Не удалось войти: {e}", file=sys.stderr)
            sys.exit(1)

    try:
        asyncio.run(listen_notifications(args.ws_url, token, args.api_url))
    except KeyboardInterrupt:
        print("\nКлиент уведомлений остановлен.")


if __name__ == "__main__":
    main()
