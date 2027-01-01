"""Join request aate hi welcome message + channel button bhejne wala Telegram bot."""
import json, os, re, time, urllib.request
from pathlib import Path

TOKEN = os.environ.get("BOT_TOKEN", "")
ADMIN_ID = os.environ.get("ADMIN_ID", "")
AUTO_APPROVE = os.environ.get("AUTO_APPROVE", "0") == "1"
BASE = Path(__file__).parent
DATA = Path(os.environ.get("STATE_DIRECTORY") or BASE) / "settings.json"
waiting = {}  # admin abhi kya bhejne wala hai
target = {}   # admin abhi kis channel ki setting badal raha hai ("0" = default)

HELP = """⚙️ Bot Settings
/channels - channel dekho aur chuno
/setcaption - welcome message badlo
/setbuttons - 1 se 4 button lagao
/setmedia - photo ya video lagao
/removemedia - photo/video hatao
/preview - dekho user ko kya dikhega
/resetchannel - channel par default message wapas
/cancel - rehne do"""
PROMPTS = {"/setcaption": "Naya caption bhejo.",
           "/setbuttons": "1 se 4 button bhejo, har button nayi line me:\n\n"
                          "Naam - https://t.me/link #r\n\n#r = red, #b = blue, #g = green (chaho to chhod do)",
           "/setmedia": "Photo ya video bhejo."}


def load_all():
    """Top level = default setting, "channels" = har channel ki alag setting."""
    cfg = {"caption": (BASE / "caption.txt").read_text(encoding="utf-8").strip(), "entities": [],
           "link": os.environ.get("CHANNEL_LINK", ""), "button": "📢 Mera Channel", "media": None,
           "channels": {}}
    if DATA.exists():
        cfg.update(json.loads(DATA.read_text(encoding="utf-8")))
    return cfg


def load(cid="0"):
    cfg = load_all()
    own = cfg["channels"].get(cid, {}).get("set", {})
    if ("link" in own or "button" in own) and "buttons" not in own:
        cfg.pop("buttons", None)  # channel ka purana single button default se upar rahe
    return {**cfg, **own}


def save(cid, **values):
    cfg = load_all()
    (cfg["channels"][cid].setdefault("set", {}) if cid != "0" else cfg).update(values)
    write(cfg)


def write(cfg):
    tmp = DATA.with_suffix(".tmp")
    tmp.write_text(json.dumps(cfg), encoding="utf-8")
    tmp.replace(DATA)


def add_channel(chat, active=True):
    cfg = load_all()
    ch = cfg["channels"].setdefault(str(chat["id"]), {})
    ch.update(title=chat.get("title", str(chat["id"])), active=active)
    write(cfg)


def api(method, data):
    req = urllib.request.Request(f"https://api.telegram.org/bot{TOKEN}/{method}",
                                 data=json.dumps(data).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=90) as r:
        return json.load(r)["result"]


def units(text):
    return len(text.encode("utf-16-le")) // 2


COLORS = {"r": "danger", "b": "primary", "g": "success"}  # red, blue, green


def url_button(name, link):
    """Naam me #r, #b ya #g ho to button us colour ka banta hai."""
    tag = re.search(r"#([rbg])(?!\w)", name, re.I)
    if tag:
        name = (name[:tag.start()] + name[tag.end():]).strip() or "📢 Mera Channel"
    button = {"text": name, "url": link}
    if tag:
        button["style"] = COLORS[tag.group(1).lower()]
    return button


def parse_buttons(text):
    """Har line: Naam - https://link #r  (1 se 4 line). Galat ho to None."""
    buttons = []
    for line in filter(None, map(str.strip, text.splitlines())):
        tag = re.search(r"\s*#[rbg](?!\w)", line, re.I)
        color = tag.group(0).strip() if tag else ""
        if tag:
            line = (line[:tag.start()] + line[tag.end():]).strip()
        match = re.fullmatch(r"(.+?)\s+[-|]\s+(https://\S+)", line)
        if not match:
            return None
        buttons.append([f"{match[1][:60]} {color}".strip(), match[2]])
    return buttons if 1 <= len(buttons) <= 4 else None


def send_welcome(chat_id, cid="0"):
    cfg = load(cid)
    data = {"chat_id": chat_id}
    buttons = cfg.get("buttons") or ([[cfg["button"], cfg["link"]]] if cfg["link"] else [])
    if buttons:
        row = [url_button(n, u) for n, u in buttons]  # 2 button ek line me
        data["reply_markup"] = {"inline_keyboard": [row[i:i + 2] for i in range(0, len(row), 2)]}
    if cfg["media"] and units(cfg["caption"]) <= 1024:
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


def name_of(cid):
    return "Default (sab channel)" if cid == "0" else load_all()["channels"][cid]["title"]


def show_channels(chat):
    channels = {k: v for k, v in load_all()["channels"].items() if v.get("active")}
    rows = [[{"text": "⭐ Default (sab channel)", "callback_data": "ch:0"}]]
    rows += [[{"text": "📢 " + v["title"], "callback_data": "ch:" + k}] for k, v in channels.items()]
    text = (f"Bot {len(channels)} channel par admin hai. Jiski setting badalni ho use chuno:" if channels else
            "Abhi koi channel nahi dikh raha. Bot ko channel me admin banao. Agar pehle se admin hai, "
            "to use hata kar dobara admin banao.")
    api("sendMessage", {"chat_id": chat, "text": text, "reply_markup": {"inline_keyboard": rows}})


def show_menu(chat, title="⚙️ Bot Settings"):
    """Settings ke colour wale buttons."""
    def btn(text, cmd, style=None):
        b = {"text": text, "callback_data": "cmd:" + cmd}
        if style:
            b["style"] = style
        return b
    rows = [[btn("📢 Channels", "/channels", "success"), btn("👁 Preview", "/preview", "success")],
            [btn("📝 Caption", "/setcaption", "primary"), btn("🔘 Buttons", "/setbuttons", "primary")],
            [btn("🖼 Photo/Video", "/setmedia"), btn("🗑 Media hatao", "/removemedia")],
            [btn("♻️ Default wapas", "/resetchannel"), btn("✖️ Cancel", "/cancel", "danger")]]
    api("sendMessage", {"chat_id": chat, "text": f"{title}\nAbhi badal rahe ho: {name_of(target.get(chat, '0'))}",
                        "reply_markup": {"inline_keyboard": rows}})


def pick_channel(query):
    api("answerCallbackQuery", {"callback_query_id": query["id"]})
    uid = query["from"]["id"]
    data = query.get("data", "")
    if str(uid) != ADMIN_ID:
        return
    if data.startswith("cmd:"):
        return admin({"chat": {"id": uid}, "text": data[4:]})
    cid = data[3:]
    if cid != "0" and cid not in load_all()["channels"]:
        return
    target[uid] = cid
    waiting.pop(uid, None)
    show_menu(uid, "✏️ Channel chun liya")


def bot_status(update):
    """Bot channel me admin bana ya hataya gaya."""
    chat, new = update["chat"], update["new_chat_member"]
    if chat["type"] == "private" or str(update["from"]["id"]) != ADMIN_ID and str(chat["id"]) not in load_all()["channels"]:
        return
    active = new["status"] == "administrator"
    add_channel(chat, active)
    if not active:
        text = f"❌ {chat.get('title')} par bot ab admin nahi hai."
    elif new.get("can_invite_users"):
        text = f"✅ Bot {chat.get('title')} par admin hai. /channels se iska message set karo."
    else:
        text = f"⚠️ Bot {chat.get('title')} par admin hai, par 'Invite users' permission OFF hai. Ise ON karo."
    api("sendMessage", {"chat_id": int(ADMIN_ID), "text": text})


def known_channel(chat):
    """Sirf owner ke channel. Purane channel pehli request par jud jate hain."""
    if str(chat["id"]) in load_all()["channels"]:
        return True
    member = api("getChatMember", {"chat_id": chat["id"], "user_id": int(ADMIN_ID)})
    if member["status"] not in ("creator", "administrator"):
        return False
    add_channel(chat)
    return True


def admin(msg):
    chat = msg["chat"]["id"]
    say = lambda t: api("sendMessage", {"chat_id": chat, "text": t})
    text = msg.get("text", "")
    cid = target.get(chat, "0")
    cfg = load(cid)
    if text == "/start":
        try:
            set_commands()
        except Exception as e:  # menu fail ho to bhi jawab jaye
            print("Commands error:", e)
    if text in PROMPTS:
        waiting[chat] = text
        return say(f"{name_of(cid)}: {PROMPTS[text]}")
    if text.startswith("/"):
        waiting.pop(chat, None)
        if text == "/channels":
            return show_channels(chat)
        if text == "/preview":
            return send_welcome(chat, cid)
        if text == "/removemedia":
            save(cid, media=None)
            return say(f"{name_of(cid)}: media hata diya.")
        if text == "/resetchannel":
            if cid == "0":
                return say("Pehle /channels se channel chuno.")
            all_cfg = load_all()
            all_cfg["channels"][cid].pop("set", None)
            write(all_cfg)
            return say(f"{name_of(cid)}: ab default message jayega.")
        return show_menu(chat)
    step = waiting.get(chat)
    if step == "/setcaption" and text:
        limit = 1024 if cfg["media"] else 4096
        if units(text) > limit:
            return say(f"Caption bada hai, {limit} characters tak rakho.")
        save(cid, caption=text, entities=msg.get("entities", []))
    elif step == "/setbuttons" and text:
        buttons = parse_buttons(text)
        if not buttons:
            return say("Format sahi nahi hai.\n\n" + PROMPTS[step])
        save(cid, buttons=buttons)
    elif step == "/setmedia" and ("photo" in msg or "video" in msg):
        if units(cfg["caption"]) > 1024:
            return say("Pehle caption 1024 characters se chhota karo.")
        save(cid, media=["photo", msg["photo"][-1]["file_id"]] if "photo" in msg
             else ["video", msg["video"]["file_id"]])
    else:
        return say(PROMPTS[step]) if step in PROMPTS else show_menu(chat)
    waiting.pop(chat)
    say(f"✅ {name_of(cid)} ke liye save ho gaya. /preview se dekho.")


def handle(update):
    if "my_chat_member" in update:
        return bot_status(update["my_chat_member"])
    if "callback_query" in update:
        return pick_channel(update["callback_query"])
    req = update.get("chat_join_request")
    if req:
        if not known_channel(req["chat"]):
            return
        try:
            send_welcome(req["user_chat_id"], str(req["chat"]["id"]))
        finally:
            if AUTO_APPROVE:
                api("approveChatJoinRequest", {"chat_id": req["chat"]["id"], "user_id": req["from"]["id"]})
        return
    msg = update.get("message")
    if not msg or msg["chat"]["type"] != "private":
        return
    if str(msg["from"]["id"]) == ADMIN_ID:
        admin(msg)
    elif msg.get("text", "").startswith("/start"):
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
                                         "allowed_updates": ["message", "chat_join_request", "my_chat_member", "callback_query"]})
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
