"""Робот скидок: читает открытые Telegram-каналы и пишет site/deals.json.
Без ИИ и платных сервисов: обычные правила. Запускается GitHub Actions 2 раза в день."""
import datetime as dt, hashlib, json, pathlib, re, sys, time
from bs4 import BeautifulSoup

ROOT = pathlib.Path(__file__).parent
OUT = ROOT / "site" / "deals.json"
TZ = dt.timezone(dt.timedelta(hours=5))

# kind: list - подборки по пунктам, single - один пост = одна акция,
# price - карточки SkidkiLive, charter - чартеры, tickets - авиабилеты
SOURCES = [
    dict(ch="astana_promoclub", name="Скидки и акции Астаны", kind="list", city="Астана"),
    dict(ch="budgetSaver", name="Budget Saver", kind="list"),
    dict(ch="SkidkiLiveKZ", name="Скидки.live", kind="price", pages=3),
    dict(ch="charterticketsme", name="Step2Travel", kind="charter", pages=2),
    dict(ch="Ticketskz", name="Tickets.kz", kind="tickets"),
    dict(ch="goldapple_kz", name="Золотое яблоко", kind="single", shop="Золотое яблоко", cat="beauty"),
    dict(ch="flip_kz", name="Flip", kind="single", shop="Flip"),
    dict(ch="freedomtravelkz", name="Freedom Travel", kind="single", shop="Freedom Travel", cat="travel"),
    dict(ch="daur_akcii", name="Даур | Выгодные предложения", kind="single"),
    dict(ch="podeshevlekz", name="Казахстан Подешевле", kind="single"),
]

MONTHS = {m: i + 1 for i, m in enumerate("январ феврал март апрел ма июн июл август сентябр октябр ноябр декабр".split())}
MON = r"(январ[ья]|феврал[ья]|марта?|апрел[ья]|ма[йя]|июн[ья]|июл[ья]|августа?|сентябр[ья]|октябр[ья]|ноябр[ья]|декабр[ья])"
OTHER_CITIES = r"Алмат|Шымкент|Караганд|Актоб|Атырау|Актау|Уральск|Костана|Павлодар|Тараз|Кызылорд|Қызылорд|Семе[йе]|Кокшетау|Талдыкорган|Усть-Кам"
EVERYWHERE = r"Астан|во всех город|по всему Казахстану|всех магазин|онлайн"
SIGNAL = r"\d\s?%|скидк|1\s?\+\s?1|в подарок|промокод|бесплатн|к[еэ]шб[еэ]к|всего за|вместо|\d\s?(?:тг|тенге|₸|[тТT])(?![\w])|FIX PRICE"
STRONG = r"\d\s?%|скидк|1\s?\+\s?1|промокод|бесплатн(?:ая|ый|о)|вместо"
JUNK = r"розыгрыш|разыгр|выигр|кредит|ипотек|депозит|честн\w+ отзыв|инвестиц|страховк|колесо"

CATS = [  # порядок важен: первое совпадение
    ("travel", r"авиа|билет\w* (?:в|на) (?:дубай|стамбул)|\bтур(?:ы|ов|а)?\b|flyarystan|air astana|отел|курорт|booking|tickets\.kz|travel|путев|аэропорт|жд билет"),
    ("fun", r"кино|kinopark|театр|концерт|аквапарк|батут|боулинг|музе|квест|каток|фильм"),
    ("market", r"magnum|магнум|\bsmall\b|\bspar\b|анвар|galmart|лавк|arbuz|арбуз|супермаркет|продукт|fix price"),
    ("food", r"кофе|coffee|espresso|\bcafe|кафе|ресторан|пицц|pizza|бургер|burger|донер|doner|суши|рамен|лапш|хинкал|плов|люля|\bkfc\b|\bwolt\b|\bglovo\b|еда|десерт|gelato|чай|bubble|бабл|какао|drinkit|завтрак|стейк|\bsf\b|\bbao\b|блюд"),
    ("beauty", r"космет|парфюм|яблоко|шампун|крем|уход\b|monamie|маникюр|салон|\bspa\b|спа\b|аптек|europharma|iherb|витамин|сыворотк|серебр|золот"),
    ("kids", r"детск|дет(?:и|ям|ей)\b|игрушк|lego|подгузник|\bребён|\bребен"),
    ("clothes", r"одежд|обув|кроссов|adidas|nike|new balance|zara|waikiki|defacto|sportmaster|спортмастер|decathlon|qazaq republic|носк|украшен|серьг|кольц|плать|куртк|outnet|sokolov"),
    ("tech", r"ноутбук|смартфон|наушник|телевизор|пылесос|техник|samsung|iphone|sulpak|технодом|dns|эврика|evrika|белый ветер|утюг|микроволн"),
    ("home", r"дом[а]?\b|кухн|посуд|текстил|полотен|аромат|мебел|книг"),
]
BRANDS = [("Яндекс Лавка", r"лавк[аеиу]"), ("Kaspi", r"kaspi"), ("Dodo pizza", r"додо|dodo"), ("Wolt", r"\bwolt\b"), ("Glovo", r"glovo"),
          ("Magnum", r"magnum|магнум"), ("FlyArystan", r"flyarystan"), ("Air Astana", r"air astana"), ("Freedom", r"freedom"), ("Arbuz", r"arbuz|арбуз"),
          ("EspressoDay", r"espresso\s?day"), ("Drinkit", r"drinkit"), ("KFC", r"\bkfc\b"), ("Halyk", r"halyk|халык"), ("Ozon", r"ozon|озон")]
EN = {"Sharm El Sheikh": "Шарм-эль-Шейх", "Dubai": "Дубай", "Phuket": "Пхукет", "Phu Quoc": "Фукуок", "Nha Trang": "Нячанг",
      "Antalya": "Анталья", "Bangkok": "Бангкок", "Mattala": "Маттала (Шри-Ланка)", "Colombo": "Коломбо", "Sanya": "Санья",
      "Da Nang": "Дананг", "Danang": "Дананг", "Pattaya": "Паттайя", "Male": "Мале", "Goa": "Гоа", "Hurghada": "Хургада",
      "Sharjah": "Шарджа", "Abu Dhabi": "Абу-Даби", "Istanbul": "Стамбул", "Kuala Lumpur": "Куала-Лумпур", "Bodrum": "Бодрум",
      "Batumi": "Батуми", "Tbilisi": "Тбилиси", "Izmir": "Измир", "Doha": "Доха", "Bali": "Бали", "Denpasar": "Бали",
      "Mopa": "Гоа (Мопа)", "Dabolim": "Гоа (Даболим)"}


# ---------- даты ----------
def month_num(w):
    w = w.lower()
    if w[:2] == "ма" and w[:3] != "мар": return 5
    return next(n for m, n in MONTHS.items() if m != "ма" and w.startswith(m))

def mk(d, m, y, post):
    """Дата с угадыванием года: без года берём ближайшую к посту."""
    try:
        if y:
            y = int(y); return dt.date(y + 2000 if y < 100 else y, int(m), int(d))
        x = dt.date(post.year, int(m), int(d))
        if (post - x).days > 90: x = dt.date(post.year + 1, int(m), int(d))
        elif (x - post).days > 270: x = dt.date(post.year - 1, int(m), int(d))
        return x
    except ValueError:
        return None

def month_end(y, m):
    return dt.date(y + m // 12, m % 12 + 1, 1) - dt.timedelta(1)

def find_end(t, post):
    """Последний день акции или None. Одиночное «с 16 декабря» - это начало, не конец."""
    ends = []
    for m in re.finditer(r"до конца\s+(?:этого\s+)?(\w+)", t, re.I):
        w = m[1].lower()
        if re.match(MON, w): ends.append(month_end(post.year, month_num(w)))
        elif w.startswith("месяц"): ends.append(month_end(post.year, post.month))
        elif w.startswith("год"): ends.append(dt.date(post.year, 12, 31))
        elif w.startswith("сегодня") or w.startswith("дня"): ends.append(post)
    for m in re.finditer(r"\bс\s+\d{1,2}\s+по\s+(\d{1,2})\b(?!\s*(?:[:.]\d|" + MON + "))", t, re.I):
        ends.append(mk(m[1], post.month, None, post))
    for m in re.finditer(r"(?<!\d)(\d{1,2})\s+" + MON + r"(?:\s+(20\d\d))?", t, re.I):
        before = t[max(0, m.start() - 22):m.start()].lower()
        if re.search(r"(?:\bс|начиная с|стартует|запланирован\w*(?: на)?|от)\s*$", before): continue
        ends.append(mk(m[1], month_num(m[2]), m[3], post))
    for m in re.finditer(r"(?<![\d.])(\d{1,2})\.(\d{2})(?:\.(20\d\d|\d\d))?(?![\d.]*\d)", t):
        if re.search(r"(?:до|по|-|–)\s*$", t[max(0, m.start() - 4):m.start()]) and 1 <= int(m[2]) <= 12:
            ends.append(mk(m[1], m[2], m[3], post))
    if re.search(r"только сегодня", t, re.I): ends.append(post)
    ends = [e for e in ends if e]
    return max(ends) if ends else None


# ---------- текст ----------
EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\u2190-\u2193\u21E0-\u21FF\uFE0F\u20E3\u200d\U000E0000-\U000E007F]")
def clean(s):
    s = EMOJI.sub(" ", s.replace("\xa0", " ").replace("−", "-"))
    s = re.sub(r"[ \t]+", " ", s)
    s = re.sub(r"\s+([,.!:;)])", r"\1", s).strip(" –—•*·|_")
    return re.sub(r"^-+\s*(?!\d)", "", s).rstrip(" -")

def cut(s, n=150):
    s = re.sub(r"\s+", " ", s).strip()
    if len(s) <= n: return s
    head = s[:n]
    p = max(head.rfind(". "), head.rfind("! "))
    return head[:p + 1] if p > n * .5 else head[:head.rfind(" ")].rstrip(",;:-– ") + "…"

def norm_money(s):
    return re.sub(r"(\d)\s?(?:тг|тенге|[тТT])(?![\w])\.?", r"\1 ₸", s)

def category(text, default="other"):
    return next((c for c, rx in CATS if re.search(rx, text, re.I)), default)

def badge(t):
    t = norm_money(t)
    if m := re.search(r"1\s?\+\s?1", t): return "1+1"
    if re.search(r"к[еэ]шб[еэ]к|бонус", t, re.I) and not re.search("скидк", t, re.I):
        if v := [int(x) for x in re.findall(r"(\d{1,2})\s?%", t)]: return f"{'до ' if len(v) > 1 else ''}{max(v)}% бонусами"
    pc = [int(x) for x in re.findall(r"(\d{1,2})\s?%", t) if 5 <= int(x) <= 99]
    if pc:
        return ("до " if re.search(r"до\s*[-–]?\s*\d{1,2}\s?%", t) or len(set(pc)) > 1 else "") + f"−{max(pc)}%"
    if m := re.search(r"скидк\w*(?: на| в| до)?\s*(\d[\d ]*) ₸", t, re.I): return f"−{m[1].strip()} ₸"
    if m := re.search(r"промокод на (\d[\d ]*) ₸", t, re.I): return f"−{m[1].strip()} ₸"
    if re.search(r"в подарок", t, re.I): return "Подарок"
    if re.search(r"бесплатн", t, re.I): return "0 ₸"
    if m := re.search(r"(\d[\d ]*) ₸", t): return f"{m[1].strip()} ₸"
    return "Промокод" if re.search("промокод", t, re.I) else "Акция"

def city_ok(t):
    return not re.search(OTHER_CITIES, t, re.I) or re.search(EVERYWHERE, t, re.I)

def deal(src, post, **k):
    text = f"{k['title']} {k.get('text', '')}"
    d = dict(cat=src.get("cat") or category(text), city=src.get("city", "Казахстан"), end=None, promo=None, old=None)
    d.update(k)
    d.update(source=src["name"], url=post["url"], posted=post["date"].isoformat())
    if d["end"]: d["end"] = d["end"].isoformat()
    # ключ без источника: одинаковые акции из двух каналов склеиваются
    key = k.get("key") or re.sub(r"\W+", "", d["title"].lower())[:24] + "|" + d["badge"] + "|" + str(d["end"])
    d.pop("key", None)
    d["id"] = hashlib.sha1(key.encode()).hexdigest()[:10]
    return d

def ttl_end(d, days):
    return (dt.date.fromisoformat(d["posted"]) + dt.timedelta(days)).isoformat()


# ---------- разбор ----------
def promo_code(t):
    m = re.search(r"промо-?код\w*[^:\n]{0,30}:\s*([A-ZА-ЯЁІ0-9][\w-]{3,19})", t, re.I)
    m = m or re.search(r"промокоду?\s+([A-Z][A-Z0-9]{3,19})\b", t)
    m = m or re.search(r"по промокоду\W{1,6}([A-Z0-9]{4,20})\b", t)
    return m[1] if m else None

def drop_tail(t):
    t = re.sub(r"(?im)^.*(поделитесь|делитесь) постом.*$|^\s*@?t\.me/\S+\s*$|^\s*@\w+\s*$|^\s*реклама\.?\s*$", "", t)
    return re.sub(r"https?://\S+", "", t)

def item_deal(src, post, raw, header=""):
    raw = drop_tail(raw)
    if re.search(JUNK, raw, re.I) or not re.search(SIGNAL, raw, re.I) or not city_ok(raw): return None
    if re.search(r"\$\s?\d|\d\s?\$", raw) and "₸" not in raw: return None
    lines = [clean(l) for l in raw.split("\n")]
    lines = [l for l in lines if l]
    if not lines: return None
    head, rest = lines[0], lines[1:]
    m = re.match(r"^(.{2,38}?)(?:\s[-–—]\s|\s-|:\s?|\s[-–—]$)(.*)$", head)
    if m and not re.match(r"промокод|акция", m[1], re.I): title, body = m[1].strip(' "'), [m[2]] + rest
    else: title, body = cut(head, 70), rest
    text = norm_money(" ".join(x if re.search(r"[.!?:,;]$", x) else x + "." for x in body if x))
    text = re.sub(r"\s*\*\s*", " ", text)
    if len(title) > 45 and (b := next((n for n, rx in BRANDS if re.search(rx, raw, re.I)), None)):
        title, text = b, norm_money(" ".join([head] + body))
    text = text[:1].upper() + text[1:]
    end = find_end(raw, post["date"])
    if not end and not re.search(r"\d\s+" + MON, raw, re.I): end = find_end(header, post["date"])
    d = deal(src, post, title=title, text=cut(text), badge=badge(raw), end=end, promo=promo_code(raw),
             cat=src.get("cat") or category(title + " " + raw), often=bool(re.search(r"ежедневно|каждый|каждую|постоянн", raw, re.I)))
    if re.search("Астан", raw): d["city"] = "Астана"
    return d

def parse_list(src, post):
    t = post["text"]
    parts = re.split(r"(?m)^\W{0,3}(?:\d{1,2})[.)]\s+", t)
    if len(parts) > 2:
        return [item_deal(src, post, p, header=parts[0]) for p in parts[1:]]
    if re.search(STRONG, t, re.I) and len(re.findall("промокод:", t, re.I)) < 3:
        return [item_deal(src, post, t)]
    return []

def parse_single(src, post):
    t = drop_tail(re.split(r"(?m)^_{1,}\s*$", post["text"])[-1])   # двуязычные посты: берём русскую часть
    if re.search(JUNK + r"|на правах PR|\$", t, re.I) or not re.search(STRONG, t, re.I) or not city_ok(t): return []
    if re.search(r"[әіңғүұқөһ]", t): return []
    lines = [clean(l) for l in t.split("\n")]
    lines = [l for l in lines if l]
    if not lines: return []
    hits = [l for l in lines if re.search(STRONG, l, re.I)]
    if not src.get("shop") and not re.search(STRONG, lines[0], re.I): return []
    brand = src.get("shop") or next((n for n, rx in BRANDS if re.search(rx, lines[0], re.I)), None)
    title = brand or cut(lines[0], 90)
    body = [l for l in hits if l != lines[0]] if not brand else ([lines[0]] if lines[0] not in hits else []) + hits
    if badge("\n".join(hits)) == "Акция": return []   # нет ни процента, ни цены, ни промокода - пользы нет
    d = deal(src, post, title=title, text=norm_money(cut(" ".join(x if re.search(r"[.!?:,;]$", x) else x + "." for x in body))),
             badge=badge("\n".join(hits)), end=find_end(t, post["date"]), promo=promo_code(t),
             **({"key": post["url"]} if src.get("shop") else {}))
    if not src.get("cat"): d["cat"] = category(t)
    if re.search("Астан", t): d["city"] = "Астана"
    return [d]

def parse_price(src, post):
    t = post["text"].replace("\xa0", " ")
    p = re.search(r"Цена со скидкой:\s*([\d ]+)₸\s*\((-\d+)%\)", t)
    avg = re.search(r"Средняя цена:\s*([\d ]+)₸", t)
    lines = [l.strip() for l in t.split("\n") if l.strip()]
    if not p or not avg or len(lines) < 2 or int(p[2]) > -25: return []
    shop, *path = [x.strip() for x in lines[1].split("/")]
    now, old = (int(re.sub(r"\D", "", x[1])) for x in (p, avg))
    cat = category(" ".join(path) + " " + lines[0], "tech")
    if re.search(r"DNS|Белый ветер|Технодом|Эврика|Sulpak|Мечта", shop, re.I) or re.search("кофемашин|пылесос|чайник|утюг", lines[0], re.I): cat = "tech"
    return [deal(src, post, title=cut(clean(lines[0]), 80), text=f"{shop}. Обычно в среднем {old:,} ₸.".replace(",", " "),
                 badge=f"−{abs(int(p[2]))}%", price=now, old=old, cat=cat, checked=True, key=shop + lines[0])]

def fmt(n): return f"{n:,}".replace(",", " ")

def flight(src, post, dest, back, price, when, end):
    return deal(src, post, title=f"Астана {'⇄' if back else '→'} {dest}", text=f"{'Туда и обратно' if back else 'В одну сторону'}, {when}",
                badge=f"от {fmt(price)} ₸", end=end, cat="travel", city="Астана", price=price, key=f"fly|{src['ch']}|{dest}|{back}")

def parse_charter(src, post):
    route, best = None, {}
    for l in post["text"].replace("\xa0", " ").split("\n"):
        l = clean(l)
        if m := re.match(r"^Astana[ -]+([A-Z][A-Za-z ]+?)([ -]+Astana)?$", l):
            route = (EN.get(m[1].strip(), m[1].strip()), bool(m[2])); continue
        if re.match(r"^[A-Z][A-Za-z -]{5,}$", l): route = None; continue
        m = re.search(r"(\d\d)\.(\d\d)(?:\s*-\s*(\d\d\.\d\d))?\s*[-=]\s*(\d{2,3} \d{3})(?!\d)", l)
        if not (m and route): continue
        day = mk(m[1], m[2], None, post["date"])
        price = int(m[4].replace(" ", ""))
        if day and day >= post["date"] and (route not in best or price < best[route][0]):
            best[route] = (price, f"{m[1]}.{m[2]}" + (f" – {m[3]}" if m[3] else ""), day)
    return [flight(src, post, r[0], r[1], p, w, d) for r, (p, w, d) in best.items()]

def parse_tickets(src, post):
    best = {}
    t = post["text"].replace("\xa0", " ")
    for m in re.finditer(r"Астана\s*(→|⇄)\s*([А-ЯЁ][\w -]+?)\s*(?:на\s+(\d{1,2} \w+)|\(([^)]+)\))\s*от\s*([\d ]+)₸", t):
        r, price = (m[2], m[1] == "⇄"), int(m[5].replace(" ", ""))
        if r not in best or price < best[r][0]:
            when = m[3] or m[4]
            first = re.match(r"(\d{1,2})(?:-\d{1,2})? (?:\w+ - \d{1,2} )?(\w+)", when)
            day = mk(first[1], month_num(first[2]), None, post["date"]) if first and re.match(MON, first[2]) else None
            best[r] = (price, when, day)
    return [flight(src, post, r[0], r[1], p, w, d) for r, (p, w, d) in best.items()]

PARSERS = dict(list=parse_list, single=parse_single, price=parse_price, charter=parse_charter, tickets=parse_tickets)


def posts_from_html(html):
    out = []
    for m in BeautifulSoup(html, "html.parser").select(".tgme_widget_message"):
        body, tm = m.select_one(".tgme_widget_message_text"), m.select_one("time[datetime]")
        if not body or not tm or not m.get("data-post"): continue
        for br in body.find_all("br"): br.replace_with("\n")
        when = dt.datetime.fromisoformat(tm["datetime"]).astimezone(TZ)
        out.append(dict(url="https://t.me/" + m["data-post"], num=int(m["data-post"].split("/")[1]), date=when.date(), text=body.get_text()))
    return out

def fetch(ch, pages):
    import requests
    posts, before = [], None
    for _ in range(pages):
        r = requests.get(f"https://t.me/s/{ch}" + (f"?before={before}" if before else ""), timeout=25,
                         headers={"User-Agent": "Mozilla/5.0 (compatible; skidki-astana/1.0)"})
        r.raise_for_status()
        got = posts_from_html(r.text)
        if not got: break
        posts = got + posts
        before = got[0]["num"]
        time.sleep(1)
    return posts

def collect(posts_by_ch, today, old=None):
    seen = {d["id"]: d.get("first") for d in (old or {}).get("deals", [])}
    best = {}
    for src in SOURCES:
        for post in posts_by_ch.get(src["ch"], []):
            try: found = PARSERS[src["kind"]](src, post)
            except Exception as e: print("не разобрал", post["url"], repr(e)); continue
            for d in filter(None, found):
                if d["cat"] == "travel" and d["title"].startswith("Астана"): keep = ttl_end(d, 3)   # цены на билеты живут недолго
                elif d.get("checked"): keep = ttl_end(d, 3)
                elif d["end"]: keep = d["end"]
                else: keep = ttl_end(d, 30 if d.get("often") else 14)
                if d["end"]: keep = min(keep, d["end"])
                if keep < today.isoformat() or (today - dt.date.fromisoformat(d["posted"])).days > 60: continue
                prev = best.get(d["id"])
                if not prev or d["posted"] >= prev["posted"]: best[d["id"]] = d
    for d in best.values(): d["first"] = seen.get(d["id"]) or d["posted"]
    return thin(sorted(best.values(), key=lambda d: (d["first"], d["posted"]), reverse=True))

def thin(deals, per_kind=3, total=24):
    """Не больше трёх похожих товаров: оставляем самые большие скидки."""
    n, keep = {}, set()
    for d in sorted((d for d in deals if d.get("checked")), key=lambda d: d["price"] / d["old"]):
        k = next((w for w in ("наушник", "гарнитур", "видеокарт", "ноутбук", "монитор", "утюг", "пылесос", "микроволн", "телевизор", "чайник", "смартфон")
                  if w in d["title"].lower()), d["title"].split()[0].lower())
        n[k] = n.get(k, 0) + 1
        if n[k] <= per_kind and len(keep) < total: keep.add(d["id"])
    return [d for d in deals if not d.get("checked") or d["id"] in keep]

def main():
    now = dt.datetime.now(TZ)
    old = json.loads(OUT.read_text("utf8")) if OUT.exists() else {}
    posts, status = {}, []
    for s in SOURCES:
        try:
            posts[s["ch"]] = fetch(s["ch"], s.get("pages", 1)); ok = bool(posts[s["ch"]])
        except Exception as e:
            print("источник недоступен:", s["ch"], repr(e)); ok = False
        status.append(dict(name=s["name"], url="https://t.me/" + s["ch"], ok=ok))
        print(s["ch"], len(posts.get(s["ch"], [])), "постов")
    deals = collect(posts, now.date(), old)
    # источник временно упал - не теряем его ещё живые акции
    dead, ids = {s["name"] for s in status if not s["ok"]}, {d["id"] for d in deals}
    deals += [d for d in old.get("deals", []) if d["source"] in dead and d["id"] not in ids
              and (d["end"] or ttl_end(d, 14)) >= now.date().isoformat()]
    if all(not s["ok"] for s in status) or not deals:
        sys.exit("Ничего не собрано - оставляю прошлую версию")
    OUT.write_text(json.dumps(dict(updated=now.isoformat(timespec="minutes"), sources=status, deals=deals), ensure_ascii=False, indent=1), "utf8")
    print("акций:", len(deals))

if __name__ == "__main__": main()
