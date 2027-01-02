"""Join request aate hi welcome message + channel button bhejne wala Telegram bot."""
import json, os, re, threading, time, urllib.request
from pathlib import Path

TOKEN = os.environ.get("BOT_TOKEN", "")
ADMIN_ID = os.environ.get("ADMIN_ID", "")
AUTO_APPROVE = os.environ.get("AUTO_APPROVE", "0") == "1"
BASE = Path(__file__).parent
DATA = Path(os.environ.get("STATE_DIRECTORY") or BASE) / "settings.json"
waiting = {}  # admin abhi kya bhejne wala hai
target = {}   # admin abhi kis channel ki setting badal raha hai ("0" = default)

MENU = [("start", "Control panel kholo"), ("channels", "Channel chuno"),
        ("preview", "Welcome message dekho"), ("broadcast", "Sab users ko message bhejo"), ("status", "Bot ka status")]
OWNER_MENU = [("addadmin", "Naya admin jodo"), ("removeadmin", "Admin hatao")]
STARTED = time.time()
pending = {}  # broadcast ka message jo confirm hona hai
running = threading.Lock()  # ek time par ek hi broadcast
PROMPTS = {
    "/setcaption": ("📝 Naya Caption",
                    "Welcome message likh kar ya paste karke bhejo.\nEmoji aur formatting waise hi rahenge."),
    "/setbuttons": ("🔘 Buttons Set Karo",
                    "Welcome button bhejo, har button nayi line me:\n\nNaam - https://t.me/link #r\n\n"
                    "🔴 #r   🔵 #b   🟢 #g\n\nButton nahi chahiye to 0 bhejo."),
    "/broadcast": ("📣 Broadcast", "Jo message sab users ko bhejna hai wo bhejo.\nText, photo, video kuch bhi chalega."),
    "/autodelete": ("⏱ Auto Delete",
                    "Broadcast kitne minute baad delete ho? Number bhejo, jaise 60\nBand karne ke liye 0"),
    "/addadmin": ("👤 Naya Admin", "Naye admin ki Telegram ID (number) bhejo.\nWo @userinfobot se apni ID le sakta hai."),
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


SEP = "\n━━━━━━━━━━━━━━\n"  # card() me heading aur body ke beech


def quoted(data):
    """Heading normal, uske niche ka hissa quote box me."""
    if SEP not in data.get("text", ""):
        return data
    title, body = data["text"].split(SEP, 1)
    units16 = lambda t: len(t.encode("utf-16-le")) // 2
    inside = body
    if len([l for l in body.split("\n") if l.strip()]) == 3:  # 3 line: 2 quote me, aakhri normal
        inside = body.rstrip().rsplit("\n", 1)[0].rstrip()
    quote = {"type": "blockquote", "offset": units16(title) + 1, "length": units16(inside)}
    return {**data, "text": f"{title}\n{body}", "entities": [*data.get("entities", []), quote]}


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
    data = bolded(quoted(data))
    req = urllib.request.Request(f"https://api.telegram.org/bot{TOKEN}/{method}",
                                 data=json.dumps(data).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=90) as r:
        return json.load(r)["result"]


def auto_on(cid):
    """Sirf channel ki apni setting. Button na dabaya ho to AUTO_APPROVE (default OFF)."""
    return load_all()["channels"].get(cid, {}).get("set", {}).get("auto", AUTO_APPROVE)


def units(text):
    return len(text.encode("utf-16-le")) // 2


COLORS = {"r": "danger", "b": "primary", "g": "success"}  # red, blue, green


SMALL_CAPS = str.maketrans("abcdefghijklmnopqrstuvwxyz", "ᴀʙᴄᴅᴇꜰɢʜɪᴊᴋʟᴍɴᴏᴘǫʀꜱᴛᴜᴠᴡxʏᴢ")


def sc(text):
    """Small caps font. Link, /command aur #colour waise hi rehte hain."""
    parts = re.split(r"(https://\S+|/\w+|#[rbgRBG](?!\w))", text)
    return "".join(p if i % 2 else p.translate(SMALL_CAPS) for i, p in enumerate(parts))


def bold(text):
    """Heading ke liye bold font."""
    return "".join(chr(0x1D5D4 + ord(c) - 65) if "A" <= c <= "Z" else
                   chr(0x1D5EE + ord(c) - 97) if "a" <= c <= "z" else c for c in text)


def card(title, body):
    """Admin reply ka ek jaisa design."""
    return f"{bold(title.upper())}\n━━━━━━━━━━━━━━\n{sc(body)}"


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
    buttons = cfg.get("buttons")
    if buttons is None:  # purani single button setting
        buttons = [[cfg["button"], cfg["link"]]] if cfg["link"] else []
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
    """Command menu sirf owner aur admins ko dikhe, baaki users ko nahi."""
    api("deleteMyCommands", {})
    api("deleteMyCommands", {"scope": {"type": "all_private_chats"}})
    for uid in [int(ADMIN_ID), *load_all().get("admins", [])]:
        menu = MENU + OWNER_MENU if str(uid) == ADMIN_ID else MENU
        try:
            api("setMyCommands", {"commands": [{"command": c, "description": d} for c, d in menu],
                                  "scope": {"type": "chat", "chat_id": uid}})
        except Exception as e:  # is admin ne abhi /start nahi kiya
            print("Commands abhi set nahi hue:", uid, e)


def is_admin(uid):
    return str(uid) == ADMIN_ID or uid in load_all().get("admins", [])


def show_admins(chat):
    admins = load_all().get("admins", [])
    if not admins:
        return api("sendMessage", {"chat_id": chat, "text": card("👤 Admin Nahi Hai", "/addadmin se naya admin jodo."),
                                   "reply_markup": {"inline_keyboard": [CANCEL_ROW]}})
    rows = [[{"text": f"🗑 {uid}", "callback_data": f"rm:{uid}", "style": "primary"}] for uid in admins]
    api("sendMessage", {"chat_id": chat, "text": card("👥 Admin Hatao", "Jise hatana hai uski ID dabao."),
                        "reply_markup": {"inline_keyboard": rows + [CANCEL_ROW]}})


def admin_list(chat):
    lines = [f"👑 Owner: {ADMIN_ID}"]
    for uid in load_all().get("admins", []):
        try:
            name = api("getChat", {"chat_id": uid}).get("first_name", "")
        except Exception:  # is admin ne abhi /start nahi kiya
            name = "(bot start nahi kiya)"
        lines.append(f"👤 {uid} {name}".rstrip())
    api("sendMessage", {"chat_id": chat, "text": card("📋 Admin List", "\n".join(lines)),
                        "reply_markup": {"inline_keyboard": [CANCEL_ROW]}})


def remove_admin(uid):
    cfg = load_all()
    if uid in cfg.get("admins", []):
        cfg["admins"].remove(uid)
        write(cfg)
    waiting.pop(uid, None)
    pending.pop(uid, None)
    try:
        api("deleteMyCommands", {"scope": {"type": "chat", "chat_id": uid}})
    except Exception as e:
        print("Commands error:", e)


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


def save_delete_job(chat, minutes, items):
    """Har broadcast ki alag file, restart ke baad bhi delete hoga."""
    job = DATA.parent / f"autodelete-{time.time_ns()}.json"
    tmp = job.with_suffix(".tmp")
    tmp.write_text(json.dumps({"chat": chat, "at": time.time() + minutes * 60, "items": items}), encoding="utf-8")
    tmp.replace(job)


def delete_due():
    for job in DATA.parent.glob("autodelete-*.json"):
        data = json.loads(job.read_text(encoding="utf-8"))
        if time.time() < data["at"]:
            continue
        done = 0
        for uid, message_id in data["items"]:
            for _ in range(3):
                try:
                    api("deleteMessage", {"chat_id": uid, "message_id": message_id})
                    done += 1
                except Exception as e:
                    wait = reason(e)[1]
                    if wait:
                        time.sleep(wait)
                        continue
                break
            time.sleep(0.05)
        job.unlink()
        api("sendMessage", {"chat_id": data["chat"], "text": card(
            "🗑 Broadcast Delete Hua", f"✅ Delete: {done}\n❌ Nahi hua: {len(data['items']) - done}")})


def cleaner():
    while True:
        try:
            delete_due()
        except Exception as e:
            print("Auto delete error:", e)
        time.sleep(10)


def show_status(chat):
    cfg = load_all()
    st = cfg.get("stats", {})
    mins = int(time.time() - STARTED) // 60
    start = time.time()
    api("getMe", {})
    ping = round((time.time() - start) * 1000)
    body = (f"🏓 Ping: {ping} ms\n⏱ Chalu: {mins // 1440}d {mins // 60 % 24}h {mins % 60}m\n"
            f"⚙️ Auto approve wale channel: {sum(auto_on(k) for k, v in cfg['channels'].items() if v.get('active'))}\n\n"
            f"👥 Total users: {len(cfg.get('users', []))}\n"
            f"📥 Aaj ki request: {st.get('today', 0) if st.get('day') == today() else 0}\n"
            f"📊 Total request: {st.get('total', 0)}\n✅ Welcome gaya: {st.get('sent', 0)}\n"
            f"❌ Nahi gaya: {st.get('failed', 0)}")
    api("sendMessage", {"chat_id": chat, "text": card("📊 Bot Status", body),
                        "reply_markup": {"inline_keyboard": [CANCEL_ROW]}})


def reason(error):
    """Telegram ne message kyon nahi liya."""
    try:
        info = json.load(error)
    except Exception:
        info = {}
    return info.get("description", str(error)).lower(), info.get("parameters", {}).get("retry_after")


def broadcast(chat, message_id, users, minutes=0):
    result = {"sent": 0, "blocked": 0, "deleted": 0, "nostart": 0, "failed": 0}
    items = []
    try:
        for uid in users:
            key = "failed"
            for _ in range(3):
                try:
                    copy = api("copyMessage", {"chat_id": uid, "from_chat_id": chat, "message_id": message_id})
                    items.append([uid, copy.get("message_id")])
                    key = "sent"
                except Exception as e:
                    why, wait = reason(e)
                    if wait:  # Telegram ne rukne ko kaha
                        time.sleep(wait)
                        continue
                    if "blocked" in why:
                        key = "blocked"
                    elif "deactivated" in why:
                        key = "deleted"
                    elif "initiate" in why or "chat not found" in why:
                        key = "nostart"
                break
            result[key] += 1
            time.sleep(0.05)
        if minutes and items:
            save_delete_job(chat, minutes, items)
        api("sendMessage", {"chat_id": chat, "reply_markup": {"inline_keyboard": [CANCEL_ROW]}, "text": card(
            "✅ Broadcast Poora Hua",
            f"👥 Total users: {len(users)}\n✅ Message gaya: {result['sent']}\n"
            f"🚫 Bot ko block kiya: {result['blocked']}\n🗑 Account delete: {result['deleted']}\n"
            f"💤 Bot start nahi kiya: {result['nostart']}\n❌ Dusri wajah se fail: {result['failed']}")})
    finally:
        running.release()


def confirm_broadcast(chat):
    cfg = load_all()
    total = len([u for u in cfg.get("users", []) if str(u) != ADMIN_ID])
    minutes = cfg.get("autodelete", 0)
    timer = f"{minutes} minute" if minutes else "OFF"
    send = {"text": sc("✅ Haan, Bhejo"), "callback_data": "cmd:bc_send", "style": "success"}
    set_time = {"text": sc(f"⏱ Delete Time: {timer}"), "callback_data": "cmd:bc_time", "style": "primary"}
    api("sendMessage", {"chat_id": chat, "text": card("📣 Confirm Karo", f"{total} users ko bhejna hai?"),
                        "reply_markup": {"inline_keyboard": [[send], [set_time], CANCEL_ROW]}})


def show_menu(chat, title="⚙️ Control Panel"):
    """Settings ke colour wale buttons."""
    def btn(text, cmd, style=None):
        b = {"text": sc(text), "callback_data": "cmd:" + cmd}
        if style:
            b["style"] = style
        return b
    cid = target.get(chat, "0")
    rows = [[btn("💎 Channels", "/channels", "success")],
            [btn("👁 Preview", "/preview", "primary"), btn("📝 Caption", "/setcaption", "primary")],
            [btn("🔘 Buttons", "/setbuttons", "primary"), btn("🖼 Photo/Video", "/setmedia", "primary")],
            [btn("🗑 Media Hatao", "/removemedia", "primary"), btn("♻️ Default Wapas", "/resetchannel", "primary")],
            [btn("📣 Broadcast", "/broadcast", "primary"), btn("📊 Status", "/status", "primary")],
            CANCEL_ROW]
    if cid != "0":  # auto approve sirf channel chunne par
        label = f"⚡ Auto Approve: {'ON' if auto_on(cid) else 'OFF'}"
        rows.insert(-2, [btn(label, "/autoapprove", "primary")])
    api("sendMessage", {"chat_id": chat, "text": card(title, f"👋 Welcome boss!\n📍 Abhi edit ho raha hai: {name_of(target.get(chat, '0'))}\n\n"
                                            "👇 Niche se option chuno"),
                        "reply_markup": {"inline_keyboard": rows}})


def pick_channel(query):
    api("answerCallbackQuery", {"callback_query_id": query["id"]})
    uid = query["from"]["id"]
    data = query.get("data", "")
    if not is_admin(uid):
        return
    if data.startswith("rm:"):
        if str(uid) != ADMIN_ID:
            return
        remove_admin(int(data[3:]))
        return show_admins(uid)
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
    if text == "bc_send":
        if chat not in pending:
            return say(card("⚠️ Kuch Nahi Hai", "Dobara /broadcast dabao."))
        if not running.acquire(blocking=False):
            return say(card("⏳ Ruko", "Pichhla broadcast abhi chal raha hai."))
        users = [u for u in load_all().get("users", []) if str(u) != ADMIN_ID]
        say(card("📤 Broadcast Shuru", f"{len(users)} users ko bhej raha hoon. Poora hone par report aayegi."))
        threading.Thread(target=broadcast, args=(chat, pending.pop(chat), users, load_all().get("autodelete", 0)), daemon=True).start()
        return
    if text == "bc_time":
        waiting[chat] = "/autodelete"
        title, body = PROMPTS["/autodelete"]
        return ask(card(title, body))
    if text in ("/addadmin", "/removeadmin", "/adminlist") and str(chat) != ADMIN_ID:
        return show_menu(chat)
    if text == "/adminlist":  # menu me jaan-boojh kar nahi hai
        waiting.pop(chat, None)
        return admin_list(chat)
    if text == "/removeadmin":
        waiting.pop(chat, None)
        return show_admins(chat)
    if text in PROMPTS:
        waiting[chat] = text
        title, body = PROMPTS[text]
        if text not in ("/broadcast", "/autodelete", "/addadmin"):
            body = f"📍 {name_of(cid)}\n\n{body}"
        return ask(card(title, body))
    if text.startswith("/"):
        waiting.pop(chat, None)
        pending.pop(chat, None)
        if text == "/channels":
            return show_channels(chat)
        if text == "/cancel":
            return cancel(chat)
        if text == "/status":
            return show_status(chat)
        if text == "/preview":
            return send_welcome(chat, cid, cancel_row=True)
        if text == "/autoapprove":
            if cid == "0":
                return ask(card("📢 Channel Chuno", "Pehle /channels se koi channel select karo."))
            save(cid, auto=not auto_on(cid))
            return show_menu(chat, "✅ Auto Approve " + ("ON" if auto_on(cid) else "OFF"))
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
    if step == "/broadcast":
        waiting.pop(chat)
        pending[chat] = msg["message_id"]
        return confirm_broadcast(chat)
    if step == "/setcaption" and text:
        limit = 1024 if cfg["media"] else 4096
        if units(text) > limit:
            return ask(card("⚠️ Caption Bada Hai", f"{limit} characters tak rakho aur dobara bhejo."))
        save(cid, caption=text, entities=msg.get("entities", []))
    elif step == "/setbuttons" and text:
        buttons = [] if text.strip() == "0" else parse_buttons(text)
        if buttons is None:
            return ask(card("⚠️ Format Sahi Nahi", PROMPTS[step][1]))
        save(cid, buttons=buttons)
    elif step == "/autodelete" and text.strip().isdigit() and int(text) <= 2800:
        minutes = int(text)
        cfg = load_all()
        cfg["autodelete"] = minutes
        write(cfg)
        waiting.pop(chat)
        if chat in pending:  # broadcast confirm wapas dikhao
            return confirm_broadcast(chat)
        return ask(card("✅ Save Ho Gaya", f"Agla broadcast {minutes} minute baad delete hoga." if minutes
                        else "Auto delete band hai."))
    elif step == "/addadmin" and text.strip().isdigit() and str(int(text)) != ADMIN_ID:
        cfg = load_all()
        if int(text) not in cfg.setdefault("admins", []):
            cfg["admins"].append(int(text))
            write(cfg)
        waiting.pop(chat)
        set_commands()
        return ask(card("✅ Admin Jud Gaya", f"🆔 {int(text)}\n\nUse bot me /start bhejne ko bolo."))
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
            if auto_on(str(req["chat"]["id"])):
                api("approveChatJoinRequest", {"chat_id": req["chat"]["id"], "user_id": req["from"]["id"]})
        return
    msg = update.get("message")
    if not msg or msg["chat"]["type"] != "private":
        return
    if is_admin(msg["from"]["id"]):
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
        text = sc("🤖 Bot Restarted ♻️")
        api("sendMessage", {"chat_id": int(ADMIN_ID), "text": text,  # quote box me dikhega
                            "entities": [{"type": "blockquote", "offset": 0,
                                          "length": len(text.encode("utf-16-le")) // 2}]})
    except Exception as e:  # owner ne abhi /start nahi kiya
        print("Restart message error:", e)
    threading.Thread(target=cleaner, daemon=True).start()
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
