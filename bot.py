"""Join request aate hi welcome message + channel button bhejne wala Telegram bot."""
import json, os, time, uuid, urllib.request, urllib.error
from pathlib import Path

TOKEN = os.environ.get("BOT_TOKEN", "")
CHANNEL_LINK = os.environ.get("CHANNEL_LINK", "")
# "1" karne par request khud approve hogi. Default: request channel me pending rehti hai.
AUTO_APPROVE = os.environ.get("AUTO_APPROVE", "0") == "1"
BUTTON_TEXT = "📢 Mera Channel"
BASE = Path(__file__).parent
MEDIA = {".jpg": ("sendPhoto", "photo"), ".jpeg": ("sendPhoto", "photo"),
         ".png": ("sendPhoto", "photo"), ".mp4": ("sendVideo", "video")}


def api(method, data, file=None):
    url = f"https://api.telegram.org/bot{TOKEN}/{method}"
    if file is None:
        body, ctype = json.dumps(data).encode(), "application/json"
    else:  # file upload (multipart)
        field, path = file
        b = uuid.uuid4().hex
        parts = []
        for k, v in data.items():
            v = v if isinstance(v, str) else json.dumps(v)
            parts.append(f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
        parts.append(f'--{b}\r\nContent-Disposition: form-data; name="{field}"; filename="{path.name}"\r\n'
                     f'Content-Type: application/octet-stream\r\n\r\n'.encode())
        parts.append(path.read_bytes() + f"\r\n--{b}--\r\n".encode())
        body, ctype = b"".join(parts), f"multipart/form-data; boundary={b}"
    req = urllib.request.Request(url, data=body, headers={"Content-Type": ctype})
    with urllib.request.urlopen(req, timeout=90) as r:
        return json.load(r)["result"]


def send_welcome(chat_id):
    text = (BASE / "caption.txt").read_text(encoding="utf-8").strip()
    markup = {"inline_keyboard": [[{"text": BUTTON_TEXT, "url": CHANNEL_LINK}]]}
    for path in sorted((BASE / "media").glob("welcome.*")):
        if path.suffix.lower() in MEDIA:
            method, field = MEDIA[path.suffix.lower()]
            return api(method, {"chat_id": chat_id, "caption": text, "reply_markup": markup}, (field, path))
    return api("sendMessage", {"chat_id": chat_id, "text": text, "reply_markup": markup})


def handle(update):
    req = update.get("chat_join_request")
    if req:
        try:
            send_welcome(req["user_chat_id"])
        finally:
            if AUTO_APPROVE:
                api("approveChatJoinRequest", {"chat_id": req["chat"]["id"], "user_id": req["from"]["id"]})
        return
    msg = update.get("message")
    if msg and msg["chat"]["type"] == "private" and msg.get("text", "").startswith("/start"):
        send_welcome(msg["chat"]["id"])


def main():
    if not TOKEN or not CHANNEL_LINK.startswith("https://t.me/"):
        raise SystemExit("BOT_TOKEN aur CHANNEL_LINK (https://t.me/...) set karo.")
    offset = 0
    print("Bot chalu hai")
    while True:
        try:
            updates = api("getUpdates", {"offset": offset, "timeout": 50,
                                         "allowed_updates": ["message", "chat_join_request"]})
        except Exception as e:
            print("Network error:", e)
            time.sleep(5)
            continue
        for u in updates:
            offset = u["update_id"] + 1
            try:
                handle(u)
            except Exception as e:  # ek user ki galti se bot band na ho
                print("Error:", e)


if __name__ == "__main__":
    main()
