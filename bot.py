"""Join request aate hi welcome message + channel button bhejne wala Telegram bot."""
import json, os, time, urllib.request
from pathlib import Path

TOKEN = os.environ.get("BOT_TOKEN", "")
ADMIN_ID = os.environ.get("ADMIN_ID", "")
AUTO_APPROVE = os.environ.get("AUTO_APPROVE", "0") == "1"
BASE = Path(__file__).parent
DATA = Path(os.environ.get("STATE_DIRECTORY") or BASE) / "settings.json"
waiting = {}  # admin abhi kya bhejne wala hai

HELP = """⚙️ Bot Settings
/setcaption - welcome message badlo
/setlink - button ka link badlo
/setbutton - button ka naam badlo
/setmedia - photo ya video lagao
/removemedia - photo/video hatao
/preview - dekho user ko kya dikhega
/cancel - rehne do"""
PROMPTS = {"/setcaption": "Naya caption bhejo.", "/setlink": "Link bhejo (https://t.me/...).",
           "/setbutton": "Button ka naam bhejo.", "/setmedia": "Photo ya video bhejo."}


def load():
    cfg = {"caption": (BASE / "caption.txt").read_text(encoding="utf-8").strip(), "entities": [],
           "link": os.environ.get("CHANNEL_LINK", ""), "button": "📢 Mera Channel", "media": None}
    if DATA.exists():
        cfg.update(json.loads(DATA.read_text(encoding="utf-8")))
    return cfg


def save(cfg):
    tmp = DATA.with_suffix(".tmp")
    tmp.write_text(json.dumps(cfg), encoding="utf-8")
    tmp.replace(DATA)


def api(method, data):
    req = urllib.request.Request(f"https://api.telegram.org/bot{TOKEN}/{method}",
                                 data=json.dumps(data).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=90) as r:
        return json.load(r)["result"]


def send_welcome(chat_id):
    cfg = load()
    data = {"chat_id": chat_id}
    if cfg["link"]:
        data["reply_markup"] = {"inline_keyboard": [[{"text": cfg["button"], "url": cfg["link"]}]]}
    if cfg["media"]:
        kind, file_id = cfg["media"]
        data.update({kind: file_id, "caption": cfg["caption"], "caption_entities": cfg["entities"]})
        return api("sendPhoto" if kind == "photo" else "sendVideo", data)
    data.update({"text": cfg["caption"], "entities": cfg["entities"]})
    return api("sendMessage", data)


def set_commands():
    """Command menu sirf owner ko dikhe, baaki users ko nahi."""
    api("deleteMyCommands", {})
    api("deleteMyCommands", {"scope": {"type": "all_private_chats"}})
    cmds = [{"command": c, "description": d} for c, d in (
        line.lstrip("/").split(" - ", 1) for line in HELP.splitlines() if line.startswith("/"))]
    try:
        api("setMyCommands", {"commands": cmds, "scope": {"type": "chat", "chat_id": int(ADMIN_ID)}})
    except Exception as e:  # owner ne abhi /start nahi kiya
        print("Commands abhi set nahi hue:", e)


def admin(msg):
    chat = msg["chat"]["id"]
    say = lambda t: api("sendMessage", {"chat_id": chat, "text": t})
    text = msg.get("text", "")
    cfg = load()
    if text == "/start":
        set_commands()
    if text in PROMPTS:
        waiting[chat] = text
        return say(PROMPTS[text])
    if text.startswith("/"):
        waiting.pop(chat, None)
        if text == "/preview":
            return send_welcome(chat)
        if text == "/removemedia":
            cfg["media"] = None
            save(cfg)
            return say("Media hata diya.")
        return say(HELP)
    step = waiting.get(chat)
    if step == "/setcaption" and text:
        limit = 1024 if cfg["media"] else 4096
        if len(text.encode("utf-16-le")) // 2 > limit:
            return say(f"Caption bada hai, {limit} characters tak rakho.")
        cfg.update(caption=text, entities=msg.get("entities", []))
    elif step == "/setlink" and text.startswith("https://") and " " not in text:
        cfg["link"] = text
    elif step == "/setbutton" and text:
        cfg["button"] = text[:64]
    elif step == "/setmedia" and ("photo" in msg or "video" in msg):
        if len(cfg["caption"].encode("utf-16-le")) // 2 > 1024:
            return say("Pehle caption 1024 characters se chhota karo.")
        cfg["media"] = (["photo", msg["photo"][-1]["file_id"]] if "photo" in msg
                        else ["video", msg["video"]["file_id"]])
    else:
        return say(PROMPTS.get(step, HELP))
    save(cfg)
    waiting.pop(chat)
    say("✅ Save ho gaya. /preview se dekho.")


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
    if not msg or msg["chat"]["type"] != "private":
        return
    text = msg.get("text", "")
    if str(msg["from"]["id"]) == ADMIN_ID:
        admin(msg)
    elif text.startswith("/start"):
        send_welcome(msg["chat"]["id"])


def main():
    if not TOKEN or not ADMIN_ID.isdigit():
        raise SystemExit("BOT_TOKEN aur ADMIN_ID set karo.")
    offset = 0
    try:
        set_commands()
    except Exception as e:
        print("Commands error:", e)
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
