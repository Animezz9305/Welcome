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

MENU = [("start", "Control panel kholo"), ("channels", "Channel chuno"),
        ("preview", "Welcome message dekho"), ("status", "Bot ka status")]
STARTED = time.time()
PROMPTS = {
    "/setcaption": ("📝 Naya Caption",
                    "Welcome message likh kar ya paste karke bhejo.\nEmoji aur formatting waise hi rahenge."),
    "/setbuttons": ("🔘 Buttons Set Karo",
                    "Welcome button bhejo, har button nayi line me:\n\nNaam - https://t.me/link #r\n\n"
                    "🔴 #r   🔵 #b   🟢 #g"),
    "/setmedia": ("🖼 Photo / Video", "Welcome ke saath jo photo ya video chahiye, wo bhejo."),
}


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


def bolded(data):
    """Har text aur caption ko Telegram bold me bhejo."""
    data = dict(data)
    for field, key in (("text", "entities"), ("caption", "caption_entities")):
        text, old = data.get(field), data.get(key) or []
        if text and "callback_query_id" not in data and not any(e["type"] in ("code", "pre") for e in old):
            length = len(text.encode("utf-16-le")) // 2
            data[key] = [{"type": "bold", "offset": 0, "length": length}, *old]
    return data


def api(method, data):
    data = bolded(data)
    req = urllib.request.Request(f"https://api.telegram.org/bot{TOKEN}/{method}",
                                 data=json.dumps(data).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=90) as r:
        return json.load(r)["result"]


def units(text):
    return len(text.encode("utf-16-le")) // 2


COLORS = {"r": "danger", "b": "primary", "g": "success"}  # red, blue, green


SMALL_CAPS = str.maketrans("abcdefghijklmnopqrstuvwxyz", "ᴀʙᴄᴅᴇꜰɢʜɪᴊᴋʟᴍɴᴏᴘǫʀꜱᴛᴜᴠᴡxʏᴢ")


def sc(text):
    """Small caps font. Link, /command aur #colour waise hi rehte hain."""
    parts = re.split(r"(https://\S+|/\w+|#[rbgRBG](?!\w))", text)
    return "".join(p if i % 2 else p.translate(SMALL_CAPS) for i, p in enumerate(parts))


def card(title, body):
    """Admin reply ka ek jaisa design."""
    return f"{sc(title)}\n━━━━━━━━━━━━━━\n{sc(body)}"


def url_button(name, link):
    """Naam me #r, #b ya #g ho to button us colour ka banta hai."""
    tag = re.search(r"#([rbg])(?!\w)", name, re.I)
    if tag:
        name = (name[:tag.start()] + name[tag.end():]).strip() or "📢 Mera Channel"
    button = {"text": sc(name), "url": link}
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


def send_welcome(chat_id, cid="0", cancel_row=False):
    cfg = load(cid)
    data = {"chat_id": chat_id}
    buttons = cfg.get("buttons") or ([[cfg["button"], cfg["link"]]] if cfg["link"] else [])
    if buttons:
        row = [url_button(n, u) for n, u in buttons]  # 2 button ek line me
        data["reply_markup"] = {"inline_keyboard": [row[i:i + 2] for i in range(0, len(row), 2)]}
    if cancel_row:
        data.setdefault("reply_markup", {"inline_keyboard": []})["inline_keyboard"].append(CANCEL_ROW)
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
    cmds = [{"command": c, "description": d} for c, d in MENU]
    try:
        api("setMyCommands", {"commands": cmds, "scope": {"type": "chat", "chat_id": int(ADMIN_ID)}})
    except Exception as e:  # owner ne abhi /start nahi kiya
        print("Commands abhi set nahi hue:", e)


def name_of(cid):
    return "Default (sab channel)" if cid == "0" else load_all()["channels"][cid]["title"]


def show_channels(chat):
    channels = {k: v for k, v in load_all()["channels"].items() if v.get("active")}
    rows = [[{"text": sc("⭐ Default (Sab Channel)"), "callback_data": "ch:0"}]]
    rows += [[{"text": "📢 " + sc(v["title"]), "callback_data": "ch:" + k}] for k, v in channels.items()]
    rows.append(CANCEL_ROW)
    body = (f"Bot {len(channels)} channel par admin hai.\nJiski setting badalni ho use chuno 👇" if channels else
            "Abhi koi channel nahi dikh raha.\nBot ko channel me admin banao. Agar pehle se admin hai, "
            "to use hata kar dobara admin banao.")
    text = card("📢 Aapke Channels", body)
    api("sendMessage", {"chat_id": chat, "text": text, "reply_markup": {"inline_keyboard": rows}})


CANCEL_ROW = [{"text": sc("✖️ Cancel"), "callback_data": "cmd:/cancel", "style": "danger"}]


def today():
    return time.strftime("%Y-%m-%d", time.gmtime(time.time() + 19800))  # India ka din


def count(ok):
    cfg = load_all()
    st = cfg.setdefault("stats", {})
    if st.get("day") != today():
        st.update(day=today(), today=0)
    st["today"] += 1
    st["total"] = st.get("total", 0) + 1
    key = "sent" if ok else "failed"
    st[key] = st.get(key, 0) + 1
    write(cfg)


def add_user(uid):
    cfg = load_all()
    if uid not in cfg.setdefault("users", []):
        cfg["users"].append(uid)
        write(cfg)


def cancel(chat):
    waiting.pop(chat, None)
    api("sendMessage", {"chat_id": chat, "text": card("✖️ Cancel Ho Gaya", "Menu ke liye /start")})


def show_status(chat):
    cfg = load_all()
    st = cfg.get("stats", {})
    mins = int(time.time() - STARTED) // 60
    body = (f"🟢 Bot: Online\n⏱ Chalu: {mins // 1440}d {mins // 60 % 24}h {mins % 60}m\n"
            f"⚙️ Auto approve: {'ON' if AUTO_APPROVE else 'OFF'}\n\n"
            f"👥 Total users: {len(cfg.get('users', []))}\n"
            f"📥 Aaj ki request: {st.get('today', 0) if st.get('day') == today() else 0}\n"
            f"📊 Total request: {st.get('total', 0)}\n✅ Welcome gaya: {st.get('sent', 0)}\n"
            f"❌ Nahi gaya: {st.get('failed', 0)}")
    api("sendMessage", {"chat_id": chat, "text": card("📊 Bot Status", body),
                        "reply_markup": {"inline_keyboard": [CANCEL_ROW]}})


def show_menu(chat, title="⚙️ Control Panel"):
    """Settings ke colour wale buttons."""
    def btn(text, cmd, style=None):
        b = {"text": sc(text), "callback_data": "cmd:" + cmd}
        if style:
            b["style"] = style
        return b
    rows = [[btn("📢 Channels", "/channels", "success")],
            [btn("👁 Preview", "/preview", "success"), btn("📝 Caption", "/setcaption", "primary")],
            [btn("🔘 Buttons", "/setbuttons", "primary"), btn("🖼 Photo/Video", "/setmedia", "primary")],
            [btn("🗑 Media Hatao", "/removemedia"), btn("♻️ Default Wapas", "/resetchannel")],
            [btn("📊 Status", "/status", "primary")],
            CANCEL_ROW]
    api("sendMessage", {"chat_id": chat, "text": card(title, f"👋 Welcome boss!\n📍 Abhi edit ho raha hai: {name_of(target.get(chat, '0'))}\n\n"
                                            "👇 Niche se option chuno"),
                        "reply_markup": {"inline_keyboard": rows}})


def pick_channel(query):
    api("answerCallbackQuery", {"callback_query_id": query["id"]})
    uid = query["from"]["id"]
    data = query.get("data", "")
    if str(uid) != ADMIN_ID:
        return
    if data in ("cmd:/cancel", "cmd:/close"):  # jis message ka Cancel dabaya, sirf wahi hate
        waiting.pop(uid, None)
        try:
            api("deleteMessage", {"chat_id": uid, "message_id": query["message"]["message_id"]})
        except Exception as e:  # bahut purana message delete nahi hota
            print("Delete error:", e)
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
    name = chat.get("title", "")
    if not active:
        text = card("❌ Admin Hata Diya", f"📢 {name}\n\nBot ab is channel par admin nahi hai.")
    elif new.get("can_invite_users"):
        text = card("✅ Channel Jud Gaya", f"📢 {name}\n\nBot admin hai. /channels se iska welcome set karo.")
    else:
        text = card("⚠️ Permission Chahiye", f"📢 {name}\n\nBot admin hai, par 'Invite users' OFF hai. Ise ON karo.")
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
    ask = lambda t: api("sendMessage", {"chat_id": chat, "text": t,
                                        "reply_markup": {"inline_keyboard": [CANCEL_ROW]}})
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
        title, body = PROMPTS[text]
        return ask(card(title, f"📍 {name_of(cid)}\n\n{body}"))
    if text.startswith("/"):
        waiting.pop(chat, None)
        if text == "/channels":
            return show_channels(chat)
        if text == "/cancel":
            return cancel(chat)
        if text == "/status":
            return show_status(chat)
        if text == "/preview":
            return send_welcome(chat, cid, cancel_row=True)
        if text == "/removemedia":
            save(cid, media=None)
            return ask(card("🗑 Media Hata Diya", f"📍 {name_of(cid)}\n\nAb sirf text aur button jayenge."))
        if text == "/resetchannel":
            if cid == "0":
                return ask(card("📢 Channel Chuno", "Pehle /channels se koi channel select karo."))
            all_cfg = load_all()
            all_cfg["channels"][cid].pop("set", None)
            write(all_cfg)
            return ask(card("♻️ Default Wapas", f"📍 {name_of(cid)}\n\nAb is channel par default message jayega."))
        return show_menu(chat)
    step = waiting.get(chat)
    if step == "/setcaption" and text:
        limit = 1024 if cfg["media"] else 4096
        if units(text) > limit:
            return ask(card("⚠️ Caption Bada Hai", f"{limit} characters tak rakho aur dobara bhejo."))
        save(cid, caption=text, entities=msg.get("entities", []))
    elif step == "/setbuttons" and text:
        buttons = parse_buttons(text)
        if not buttons:
            return ask(card("⚠️ Format Sahi Nahi", PROMPTS[step][1]))
        save(cid, buttons=buttons)
    elif step == "/setmedia" and ("photo" in msg or "video" in msg):
        if units(cfg["caption"]) > 1024:
            return ask(card("⚠️ Caption Bada Hai", "Photo/video ke liye pehle caption 1024 characters se chhota karo."))
        save(cid, media=["photo", msg["photo"][-1]["file_id"]] if "photo" in msg
             else ["video", msg["video"]["file_id"]])
    else:
        return ask(card(*PROMPTS[step])) if step in PROMPTS else show_menu(chat)
    waiting.pop(chat)
    ask(card("✅ Save Ho Gaya", f"📍 {name_of(cid)}\n\n/preview se dekho user ko kya dikhega."))


def handle(update):
    if "my_chat_member" in update:
        return bot_status(update["my_chat_member"])
    if "callback_query" in update:
        return pick_channel(update["callback_query"])
    req = update.get("chat_join_request")
    if req:
        if not known_channel(req["chat"]):
            return
        add_user(req["from"]["id"])
        ok = False
        try:
            send_welcome(req["user_chat_id"], str(req["chat"]["id"]))
            ok = True
        finally:
            count(ok)
            if AUTO_APPROVE:
                api("approveChatJoinRequest", {"chat_id": req["chat"]["id"], "user_id": req["from"]["id"]})
        return
    msg = update.get("message")
    if not msg or msg["chat"]["type"] != "private":
        return
    if str(msg["from"]["id"]) == ADMIN_ID:
        admin(msg)
    elif msg.get("text", "").startswith("/start"):
        add_user(msg["from"]["id"])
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
    try:
        api("sendMessage", {"chat_id": int(ADMIN_ID),
                            "text": card("🔄 Bot Restart Ho Gaya", "🟢 Bot ab chalu hai.\nMenu ke liye /start")})
    except Exception as e:  # owner ne abhi /start nahi kiya
        print("Restart message error:", e)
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
