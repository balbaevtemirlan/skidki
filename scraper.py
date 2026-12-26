"""Робот скидок: читает открытые Telegram-каналы и пишет site/deals.json.
Без ИИ и платных сервисов: обычные правила. Запускается GitHub Actions 2 раза в день."""
import datetime as dt, hashlib, json, pathlib, re, sys, time
from urllib.parse import urljoin
from bs4 import BeautifulSoup

ROOT = pathlib.Path(__file__).parent
OUT = ROOT / "site" / "deals.json"
TZ = dt.timezone(dt.timedelta(hours=5))

# kind: list - подборки по пунктам, single - один пост = одна акция,
# price - карточки SkidkiLive, charter - чартеры, tickets - авиабилеты
SOURCES = [
    dict(wear=True, ch="astana_promoclub", name="Скидки и акции Астаны", kind="list", city="Астана"),
    dict(wear=True, ch="budgetSaver", name="Budget Saver", kind="list"),
    dict(ch="SkidkiLiveKZ", name="Скидки.live", kind="price", pages=3),
    dict(ch="charterticketsme", name="Step2Travel", kind="charter", pages=2),
    dict(ch="Ticketskz", name="Tickets.kz", kind="tickets"),
    dict(ch="goldapple_kz", name="Золотое яблоко", kind="single", shop="Золотое яблоко", cat="beauty"),
    dict(ch="flip_kz", name="Flip", kind="single", shop="Flip"),
    dict(ch="freedomtravelkz", name="Freedom Travel", kind="single", shop="Freedom Travel", cat="travel"),
    dict(wear=True, ch="daur_akcii", name="Даур | Выгодные предложения", kind="single"),
    dict(wear=True, ch="podeshevlekz", name="Казахстан Подешевле", kind="single"),
    dict(wear=True, ch="morepodeshevle", name="Подешевле: акции", kind="single", pages=2),
    dict(ch="hottour24kz", name="Hot Tour", kind="hotel", pages=2),
    dict(ch="KAZTOUR_OFFICIAL", name="Kaztour", kind="kaztour", pages=2),
    dict(ch="poehali_astana", name="Поехали с нами", kind="country"),
    dict(ch="HT_kz", name="HT.KZ", kind="htkz", pages=2),
]

MONTHS = {m: i + 1 for i, m in enumerate("январ феврал март апрел ма июн июл август сентябр октябр ноябр декабр".split())}
MON = r"(январ[ья]|феврал[ья]|марта?|апрел[ья]|ма[йя]|июн[ья]|июл[ья]|августа?|сентябр[ья]|октябр[ья]|ноябр[ья]|декабр[ья])"
OTHER_CITIES = r"Алмат|Шымкент|Караганд|Актоб|Атырау|Актау|Уральск|Костана|Павлодар|Тараз|Кызылорд|Қызылорд|Семе[йе]|Кокшетау|Талдыкорган|Усть-Кам|Апорт|Мерей|Есентай|Сатпаев"
EVERYWHERE = r"Астан|во всех город|по всему Казахстану|всех магазин|онлайн"
SIGNAL = r"\d\s?%|скидк|распродаж|\b\d\s?[+=]\s?\d\b|\b\d по цене \d|1\s?\+\s?1|в подарок|промокод|бесплатн|к[еэ]шб[еэ]к|всего за|вместо|\d\s?(?:тг|тенге|₸|[тТT])(?![\w])|FIX PRICE"
STRONG = r"\d\s?%|скидк|распродаж|\b\d\s?[+=]\s?\d\b|\b\d по цене \d|1\s?\+\s?1|промокод|бесплатн(?:ая|ый|о)|вместо"
JUNK = r"розыгрыш|разыгр|выигр|кредит|ипотек|депозит|честн\w+ отзыв|инвестиц|страховк|колесо"

WEAR_RX = (r"одежд|обувь|обуви|кроссов|пуховик|джинс|adidas|\bnike\b|new balance|\bzara\b|\bh&m\b|bershka|pull\s?&\s?bear|stradivarius|massimo dutti|\bmango\b|waikiki|de\s?facto|\bkoton\b|colin.?s\b"
           r"|gloria jeans|o.?stin\b|sinsay|reserved|cropp|\bkimex\b|intertop|интертоп|спортмастер|sportmaster|decathlon|qazaq republic|tommy hilfiger|calvin klein|lacoste|levi.?s|\becco\b|\bkari\b|orchestra|mark formelle|uniqlo|\blime\b")
MALLS = [("MEGA Silk Way", r"mega silk|мега силк|силк\s?вэ?е?й|silk\s?way"), ("Хан Шатыр", r"хан\s?шатыр|khan\s?shatyr"), ("Keruen", r"керуен|keruen"), ("Asia Park", r"asia park|азия парк"),
         ("Abu Dhabi Plaza", r"abu dhabi plaza|абу-?\s?даби плаза"), ("Сарыарка", r"(?:трц|тц|тд)\s*[«\"“]?сарыарка"), ("Аружан", r"(?:трц|тц|тд)\s*[«\"“]?аружан"), ("Евразия", r"(?:трц|тц|тд)\s*[«\"“]?евразия"), ("Green Mall", r"green mall")]
def malls(t): return ", ".join(n for n, rx in MALLS if re.search(rx, t, re.I))
CATS = [  # порядок важен: первое совпадение
    ("travel", r"авиа|билет\w* (?:в|на) (?:дубай|стамбул)|\bтур(?:ы|ов|а)?\b|flyarystan|air astana|отел|курорт|booking|tickets\.kz|travel|путев|аэропорт|жд билет"),
    ("food", r"\bkfc\b|dodo|додо|ресторан|кофейн"),
    ("fun", r"кино|kinopark|театр|концерт|аквапарк|батут|боулинг|музе|квест|каток|фильм"),
    ("market", r"magnum|магнум|\bsmall\b|\bspar\b|анвар|galmart|лавк|arbuz|арбуз|супермаркет|продукт|fix price"),
    ("food", r"кофе|coffee|espresso|\bcafe|кафе|ресторан|пицц|pizza|бургер|burger|донер|doner|суши|рамен|лапш|хинкал|плов|люля|\bkfc\b|\bwolt\b|\bglovo\b|еда|десерт|gelato|чай|bubble|бабл|какао|drinkit|завтрак|стейк|\bsf\b|\bbao\b|блюд"),
    ("health", r"аптек|europharma|биосфер|iherb|витамин|анализ|клиник|стоматолог|чек-?ап|медицин"),
    ("beauty", r"космет|парфюм|яблоко|шампун|крем|уход\b|monamie|маникюр|салон|\bspa\b|спа\b|аптек|europharma|iherb|витамин|сыворотк|серебр|золот"),
    ("kids", r"детск|дет(?:и|ям|ей)\b|игрушк|lego|подгузник|\bребён|\bребен"),
    ("clothes", r"одежд|обув|кроссов|adidas|nike|new balance|zara|waikiki|defacto|sportmaster|спортмастер|decathlon|qazaq republic|носк|украшен|серьг|кольц|плать|куртк|outnet|sokolov"),
    ("tech", r"ноутбук|смартфон|наушник|телевизор|пылесос|техник|samsung|iphone|sulpak|технодом|dns|эврика|evrika|белый ветер|утюг|микроволн"),
    ("home", r"дом[а]?\b|кухн|посуд|текстил|полотен|аромат|мебел|книг"),
]
BRANDS = [("Яндекс Лавка", r"лавк[аеиу]"), ("Kaspi", r"kaspi"), ("Dodo pizza", r"додо|dodo"), ("Wolt", r"\bwolt\b"), ("Glovo", r"glovo"),
          ("Magnum", r"magnum|магнум"), ("FlyArystan", r"flyarystan"), ("Air Astana", r"air astana"), ("Freedom", r"freedom"), ("Arbuz", r"arbuz|арбуз"),
          ("EspressoDay", r"espresso\s?day"), ("Drinkit", r"drinkit"), ("KFC", r"\bkfc\b"), ("Halyk", r"halyk|халык"), ("Ozon", r"ozon|озон"), ("SHIK x Drinkit", r"shik")]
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
    # магазин одежды важнее прочих слов, но бонусы банка «за одежду» - не распродажа
    if re.search(WEAR_RX, text, re.I) and not re.search(r"\bбанк|bank\b|к[еэ]шб[еэ]к|\bпицц|кофе|бургер|плов", text, re.I): return "clothes"
    bank = re.search(r"\bбанк|bank\b", text, re.I)
    return next((c for c, rx in CATS if re.search(rx, text, re.I) and not (bank and c == "clothes")), default)

def badge(t):
    t = norm_money(t)
    if m := re.search(r"\b(\d)\s?\+\s?(\d)\s?=\s?(\d)\b", t): return f"{m[1]}+{m[2]}={m[3]}"
    if m := re.search(r"\b([2-5])\s?=\s?([1-4])\b", t): return f"{m[1]}={m[2]}"
    if m := re.search(r"\b([2-5]) по цене ([1-4])", t): return f"{m[1]}={m[2]}"
    if m := re.search(r"1\s?\+\s?1", t): return "1+1"
    if re.search(r"к[еэ]шб[еэ]к|бонус", t, re.I) and not re.search("скидк", t, re.I):
        if v := [int(x) for x in re.findall(r"(\d{1,2})\s?%", t)]: return f"{'до ' if len(v) > 1 else ''}{max(v)}% бонусами"
    pc = [int(x) for x in re.findall(r"(\d{1,2})\s?%", t) if 5 <= int(x) <= 99]
    if pc:
        return ("до " if re.search(r"до\s*[-–]?\s*\d{1,2}\s?%", t) or len(set(pc)) > 1 else "") + f"−{max(pc)}%"
    if m := re.search(r"скидк\w*(?: на| в| до)?\s*(\d[\d ]*) ₸", t, re.I): return f"−{m[1].strip()} ₸"
    if m := re.search(r"промокод на (\d[\d ]*) ₸", t, re.I): return f"−{m[1].strip()} ₸"
    if re.search(r"в подарок", t, re.I): return "Подарок"
    if re.search(r"бесплатн", t, re.I): return "Бесплатно"
    if re.search(r"распродаж", t, re.I): return "Распродажа"
    if m := re.search(r"(\d[\d ]*) ₸", t): return f"{m[1].strip()} ₸"
    return "Промокод" if re.search("промокод", t, re.I) else "Акция"

def city_ok(t):
    return not re.search(OTHER_CITIES, t, re.I) or re.search(EVERYWHERE, t, re.I)

def deal(src, post, **k):
    text = f"{k['title']} {k.get('text', '')}"
    d = dict(kind="promo", cat=src.get("cat") or category(text), city=src.get("city", "Казахстан"), end=None, promo=None, old=None, photo=post.get("photo"))
    d.update(k)
    d.update(source=src["name"], url=post["url"], posted=post["date"].isoformat())
    if d["end"]: d["end"] = d["end"].isoformat()
    if d["kind"] == "promo" and (m := malls(text + " " + post.get("text", "") if len(post.get("text", "")) < 700 else text)): d.update(mall=m, city="Астана")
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
    text = re.sub(r"\s*(?:Условия акции|Подробности|Адреса):[\s.]*$", "", text)
    text = re.sub(r"^Если .{5,90}?, то (?:можно )?", "", text)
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
    hits = [re.sub(r"^[^?.!]{3,40}\?\s*", "", h) or h for h in hits]
    brand = src.get("shop") or next((n for n, rx in BRANDS if re.search(rx, lines[0], re.I)), None)
    title = brand or cut(lines[0], 90)
    body = [l for l in hits if l != lines[0]] if not brand else hits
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
    return [deal(src, post, title=cut(clean(lines[0]), 80), text="Старая цена: средняя за прошлое время",
                 badge=f"−{abs(int(p[2]))}%", price=now, old=old, cat=cat, checked=True, kind="product", shop=shop, key=shop + lines[0])]

def fmt(n): return f"{n:,}".replace(",", " ")

def flight(src, post, dest, back, price, when, end):
    return deal(src, post, title=f"Астана {'⇄' if back else '→'} {dest}", text=f"{'Туда и обратно' if back else 'В одну сторону'}, {when}",
                badge=f"от {fmt(price)} ₸", end=end, cat="travel", kind="ticket", photo=None, dest=dest, back=back, when=when, city="Астана", price=price, key=f"fly|{src['ch']}|{dest}|{back}")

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

# ---------- туры ----------
def money(s): return int(re.sub(r"\D", "", s))
NBSP = str.maketrans({"\xa0": " ", "\u202f": " ", "\u2009": " "})

def parse_hotel(src, post):
    """Hot Tour: один пост - один отель, есть цена до скидки."""
    t = post["text"].translate(NBSP)
    p = re.search(r"([\d ]{6,}) ₸ за двоих(?:\s*\(было ([\d ]{6,}) ₸)?", t)
    if not p or not re.search(r"Вылет:?\s*из Астаны", t): return []
    get = lambda k: (m[1].strip() if (m := re.search(k + r":\s*(.+)", t)) else "")
    hotel = next((clean(l.split("⭐")[0]) for l in t.split("\n") if "⭐" in l), "")
    stars = max((l.count("⭐") for l in t.split("\n")), default=0)
    when = re.search(r"(\d{1,2}) " + MON + r"\s*·\s*([\d+]+) ноч", t)
    if not hotel or not when: return []
    day = mk(when[1], month_num(when[2]), None, post["date"])
    price, old = money(p[1]), money(p[2]) if p[2] else None
    return [deal(src, post, kind="tour", cat="travel", city="Астана", title=hotel, stars=stars, place=clean(get("Курорт") or get("Страна")),
                 text=clean(re.sub(r"\(.*?\)", "", get("Питание"))).capitalize(), when=f"{when[1]} {when[2]}, {when[3]} ноч.", price=price, old=old,
                 badge=f"−{round(100 - price * 100 / old)}%" if old else "Тур", end=day, key="tour|" + hotel + str(day))]

def parse_kaztour(src, post):
    t = post["text"].translate(NBSP)
    head = "\n".join(t.split("\n")[:3])
    m = re.search(r"тур\w* (?:на|в|во) ([А-ЯЁ][\wа-яё -]+?) из Астаны", head)
    w = re.search(r"Вылет (\d{1,2}) " + MON, head)
    if not m or not w: return []
    day = mk(w[1], month_num(w[2]), None, post["date"])
    out = []
    n0 = re.search(r"(\d+) ночей", t)
    for l in t.split("\n"):
        x = re.match(r"^\W*([A-Z][\w&' -]{6,60}?)(?: (\d)★)?(?: · ([^—]+?))? — от ([\d ]{6,}) ₸\s*$", l)
        if x and not re.search("детей|ребён", l):
            out.append(deal(src, post, kind="tour", cat="travel", city="Астана", photo=None, title=x[1].strip(), stars=int(x[2] or (5 if "отели 5★" in head else 0)), place=m[1],
                            text=(x[3] or ("Всё включено" if "All Inclusive" in head else "")).strip().capitalize(), when=f"{w[1]} {w[2]}" + (f", {n0[1]} ноч." if n0 else ""),
                            price=money(x[4]), badge="Тур", end=day, key="tour|" + x[1] + str(day)))
        if re.search("семь[её]й|один реб", l): break      # дальше цены не на двоих
    return out[:4]

COUNTRY = {"оаэ": "ОАЭ", "египет": "Египет", "таиланд": "Таиланд", "турци": "Турция", "шри-ланк": "Шри-Ланка", "вьетнам": "Вьетнам", "мальдив": "Мальдивы",
           "грузи": "Грузия", "инди": "Индия (Гоа)", "хайнан": "Хайнань", "чехи": "Чехия", "катар": "Катар", "малайзи": "Малайзия", "бали": "Бали", "занзибар": "Занзибар", "маврики": "Маврикий"}
def country(s): return next((v for k, v in COUNTRY.items() if k in s.lower()), None)

def parse_country(src, post):
    """Поехали с нами: минимальная цена тура на двоих по странам."""
    t = post["text"].translate(NBSP); found = {}
    if "за 2 взрослых" not in t: return []
    def add(c, price):
        if c and (c not in found or price < found[c]): found[c] = price
    if re.search(r"Прямые рейсы из Астаны", t):
        block = re.split(r"рейсы из Алматы", re.split(r"рейсы из Астаны", t, maxsplit=1)[1])[0]
        for l in block.split("\n"):
            if m := re.search(r"от ([\d ]{6,}) ₸", l): add(country(l), money(m[1]))
    else:
        head = " ".join(t.split("\n")[:2])
        m = re.search(r"Вылет из Астаны:?\s*\n[^\n]*?от ([\d ]{6,}) ₸", t) or re.search(r"Астан[аы]\s*⇝\s*от ([\d ]{6,}) ₸", t)
        if m and "лето" not in head: add(country(head), money(m[1]))
    return [deal(src, post, kind="country", cat="travel", city="Астана", title=c, text="Перелёт, отель, трансфер, страховка", price=p, badge=f"от {fmt(p)} ₸", photo=None, key="country|" + c) for c, p in found.items()]

SHORT = {"янв": 1, "фев": 2, "мар": 3, "апр": 4, "май": 5, "мая": 5, "июн": 6, "июл": 7, "авг": 8, "сен": 9, "окт": 10, "ноя": 11, "дек": 12}
def parse_htkz(src, post):
    t, best = post["text"].translate(NBSP), {}
    for m in re.finditer(r"Астана\s*(→|⇄)\s*([А-ЯЁ][\w -]+?),\s*(\d{1,2}) ([а-я]{3})\w*(?:\s*–\s*(\d{1,2}) ([а-я]{3})\w*)?\s*•\s*([\d ]{5,}) ₸", t):
        if m[4] not in SHORT: continue
        dest = {"Шарм": "Шарм-эль-Шейх"}.get(m[2].strip(), m[2].strip())
        day, back = mk(m[3], SHORT[m[4]], None, post["date"]), m[1] == "⇄"
        when = f"{int(m[3]):02d}.{SHORT[m[4]]:02d}" + (f" – {int(m[5]):02d}.{SHORT[m[6]]:02d}" if m[5] and m[6] in SHORT else "")
        if (dest, back) not in best or money(m[7]) < best[dest, back][0]: best[dest, back] = (money(m[7]), when, day)
    return [flight(src, post, d, b, p, w, e) for (d, b), (p, w, e) in best.items()]


# ---------- сайты ----------
UA = "Mozilla/5.0 (compatible; skidki-astana/1.0; +https://balbaevtemirlan.github.io/skidki/)"
WEB = [dict(name="Wolt", url="https://wolt.com/ru/kaz/nur-sultan"), dict(name="FoodSave", url="https://foodsave.kz/"),
       dict(name="Magnum", url="https://magnum.kz:1337/api/new-product?cunt=500&city=astana", site="https://magnum.kz/catalog?city=astana"),
       dict(name="Europharma", url="https://ast.europharma.kz/catalog?segment=special", pages=9),
       dict(name="Олимп", url="https://kdlolymp.kz/promotions"), dict(name="Invivo", url="https://invivo.kz/ru/astana/"),
       dict(name="32top", url="https://www.32top.kz/astana/discount/"),
       dict(name="Kimex", url="https://kimex.kz/catalog/zhenskoe/sale/"),
       dict(name="Decathlon", url="https://decathlon.kz/collections/rasprodazha-zhenshiny/products.json?limit=250", site="https://decathlon.kz/collections/rasprodazha-zhenshiny"),
       dict(name="Qazaq Republic", url="https://qazaqrepublic.com/ru/shop?filter%5BonSale%5D=true"),
       dict(name="Asia Park", url="https://astana.asiapark.kz/ru/"), dict(name="Хан Шатыр", url="https://www.khanshatyr.com/ru/news")]
def strings(el): return [s for s in (x.strip() for x in el.stripped_strings) if s]

def parse_wolt(html, today):
    src, out = dict(name="Wolt"), {}
    sel = 'a[aria-hidden="true"][href*="/nur-sultan/"]'
    for a in BeautifulSoup(html, "html.parser").select(sel):
        slug, box = a["href"].split("?")[0], a
        if slug in out: continue
        while box.parent and len(box.parent.select(sel)) <= 1: box = box.parent
        for x in box.find_all(["noscript", "style", "script"]): x.extract()
        s = strings(box)
        # берём скидки самих заведений; «40%, макс. 2 900» - общая акция Wolt для новых заказов
        if len(s) < 2 or not (m := re.match(r"^[-−–](\d{1,2})% на блюда$", s[0])): continue
        img = a.find("img"); rate = next((x for x in s[2:] if re.fullmatch(r"\d\.\d|10\.0", x)), None)
        about = next((clean(x) for x in s[2:] if len(x) > 6 and not re.search(r"\d{2}-\d{2}|KZT", x)), "")
        out[slug] = deal(src, dict(url=urljoin("https://wolt.com", slug), date=today, photo=img and img.get("src")), kind="venue", cat="food", city="Астана",
                         title=clean(s[1]), text=cut(about, 60), rate=rate, pct=int(m[1]), badge=f"−{m[1]}%", key="wolt|" + slug)
    return sorted(out.values(), key=lambda d: (-d["pct"], -float(d["rate"] or 0)))[:30]

def parse_foodsave(html, today):
    src, soup, stores, out = dict(name="FoodSave"), BeautifulSoup(html, "html.parser"), {}, []
    norm = lambda s: re.sub(r"\W+", "", s).lower()
    for sc in soup.select('script[type="application/ld+json"]'):
        try: j = json.loads(sc.string or "")
        except ValueError: continue
        for i in (j.get("itemListElement") or []) if isinstance(j, dict) else []:
            it = i.get("item") if isinstance(i, dict) else None
            if isinstance(it, dict) and it.get("name"):
                stores[norm(it["name"])] = (it.get("url"), (it.get("address") or {}).get("streetAddress", ""), it.get("image"))
    for art in soup.select("article"):
        s = [x.translate(NBSP) for x in strings(art)]; text = re.sub(r"\|\s*₸", " ₸", "|".join(s))
        prices = [money(x) for x in re.findall(r"(\d[\d ]*) ₸", text)]
        if len(prices) < 2 or prices[-1] >= prices[-2]: continue
        old, price = prices[-2:]
        names = [x for x in s if not re.search(r"₸|^\d+( шт)?$|^шт$", x)]
        if len(names) < 2: continue
        title, shop = names[-1], " ".join(names[:-1])
        url, addr, simg = stores.get(norm(shop), (None, "", None))
        addr = ", ".join(x for x in (y.strip(" ,") for y in addr.split("\u200b")) if x)
        img = art.find("img"); u = img.get("src") if img else None
        if not u or u.startswith("data:"): u = simg
        left = re.search(r"(\d+)\|? ?шт", text)
        out.append(deal(src, dict(url=url or "https://foodsave.kz/", date=today, photo=u and urljoin("https://foodsave.kz/", u)), kind="product", cat="food", city="Астана",
                        title=clean(title), shop=clean(re.split(r"\s*\|\s*", shop)[0]), addr=addr, price=price, old=old, badge=f"−{round(100 - price * 100 / old)}%",
                        text=f"Осталось {left[1]} шт." if left else "", key="fs|" + shop + title))
    return out

GROUPS = [  # полки супермаркета, порядок важен
    ("sweet", r"паста «(?:milka|nutella)"), ("grocery", r"^пюре «|^лапша|^соус|^приправ|^печень трески|^уксус"),
    ("home", r"порошок|гель|шампун|кондиционер|средств|паст\w* зубн|щетк|прокладк|бумага|салфет|фольг|колготк|крем[- ]|крем «|мыло|для мытья|для волос|kerasys"),
    ("ready", r"рулет|манты|крылья|гриль|салат|плов|пельмен|вареник|кордон|заморозк"),
    ("fruit", r"банан|яблок[оа] «|яблоко кг|мандарин|апельсин [а-я]+ кг|апельсин кг|лимон кг|груш|виноград|картоф|морков|лук |капуст|помидор|томаты|огурцы кг|перец|свекл|киви|гранат"),
    ("drink", r"напиток|вода|сок |нектар|лимонад|чай|кофе|какао|шампанск|морс"),
    ("meat", r"говядин|баранин|свинин|тушк|цыпл|курин|филе|грудинк|ребр|колбас|сосиск|сервелат|сельд|селедк|рыба|фарш|индейк|окорочк"),
    ("milk", r"молок|кефир|йогурт|сыр|творог|сметан|масло слив|«президент» слив|сливки|яйцо «луг|яйцо (?!«kinder)|айран|молокосод"),
    ("sweet", r"конфет|шоколад|батончик|печенье|вафли|торт|карамель|драже|халва|набор подар|яйцо «kinder|паста «milka|чипсы|крекер|мармелад|мороженое"),
]
def shelf(name): return next((g for g, rx in GROUPS if re.search(rx, name.lower())), "grocery")

def nice(name):
    """ГОРОШЕК «BONDUELLE» ЗЕЛЕНЫЙ 425 МЛ -> Горошек «Bonduelle» зеленый 425 мл"""
    s = re.sub(r"\s+в ассортименте|\s+в асс\.?", "", re.sub(r"\s+", " ", name).strip().lower())
    s = re.sub(r"«([^»]+)»", lambda m: "«" + " ".join(w[:1].upper() + w[1:] for w in m[1].split(" ")) + "»", s)
    s = re.sub(r"(\d)\s?(гр|г)\b", r"\1 г", s); s = re.sub(r"(\d)\s?(мл|л|кг|шт)\b", r"\1 \2", s)
    return s[:1].upper() + s[1:]

def parse_magnum(text, today):
    out, src = [], dict(name="Magnum")
    for x in json.loads(text):
        name, old, price, end = x.get("name") or "", x.get("start_price"), x.get("final_price"), x.get("action_end")
        if not name or not old or not price or price >= old * .92 or not end: continue
        if re.search(r"пиво|вино |водка|коньяк|виски|сигарет|шампанское (?!детское)", name.lower()): continue
        out.append(deal(src, dict(url="https://magnum.kz/catalog?city=astana", date=today, photo=x.get("image") and urljoin("https://magnum.kz:1337", x["image"])),
                        kind="product", cat="market", sub=shelf(name), city="Астана", title=nice(name), shop="Magnum", price=int(price), old=int(old),
                        badge=f"−{round(100 - price * 100 / old)}%", text="", end=dt.date.fromisoformat(end[:10]), key="magnum|" + name))
    return sorted(out, key=lambda d: d["price"] / d["old"])

# лекарства не рекламируем: только уход, гигиена, детское и питание
DRUG = r"табл|капс|\bамп|р-р|\bмг\b|\d\s?мг|мкг|\bмазь|суспенз|раствор|капли|инъекц|шприц|\bсупп|\bтаб\b|леденц|биологически акт|\bбад\b|для похуд|семав|вегов|оземп"
def parse_europharma(html, today):
    soup, out, like = BeautifulSoup(html, "html.parser"), {}, {}
    for img in soup.find_all("img"):
        box = img
        for _ in range(8):
            box = box.parent
            if box is None or len(re.findall("₸", box.get_text())) >= 2: break
        if box is None: continue
        s = [x.translate(NBSP) for x in strings(box)]; text = re.sub(r"\|\s*₸", " ₸", "|".join(s))
        if len(text) > 700 or not re.search(r"\d%", text): continue
        prices = [money(x) for x in re.findall(r"(\d[\d ]*) ₸", text)]
        a = next((x for x in box.find_all("a", href=True) if len(x["href"]) > 3), None)
        if len(prices) < 2 or not a or prices[-2] >= prices[-1]: continue
        price, old = prices[-2:]
        names = [x for x in s if not re.search(r"₸|кешбэк|производитель|^[\d\s%-]+$|^0-0-|в корзину|скидка", x, re.I)]
        if not names: continue
        name = max(names, key=len); url = urljoin("https://ast.europharma.kz", a["href"])
        if re.search(DRUG, name, re.I) or url in out: continue
        k = " ".join(name.lower().split()[:3]); like[k] = like.get(k, 0) + 1
        if like[k] > 1: continue
        u = img.get("data-src") or img.get("src") or ""
        out[url] = deal(dict(name="Europharma"), dict(url=url, date=today, photo=None if not u or u.startswith("data:") else urljoin("https://ast.europharma.kz", u)),
                        kind="product", cat="health", city="Астана", title=cut(nice(name) if name.isupper() else clean(name), 90), shop="Europharma", text="",
                        price=price, old=old, badge=f"−{round(100 - price * 100 / old)}%", key="euro|" + url)
    brand, res = {}, []                             # не больше трёх товаров одной марки
    for d in sorted(out.values(), key=lambda d: d["price"] / d["old"]):
        k = re.sub(r"\W", "", " ".join(d["title"].lower().split()[:2] if d["title"].lower().startswith("baby") else d["title"].lower().split()[:1]))
        brand[k] = brand.get(k, 0) + 1
        if brand[k] <= 3: res.append(d)
    return res[:24]

def parse_olymp(html, today, get=None):
    soup, out = BeautifulSoup(html, "html.parser"), {}
    for a in soup.select('a[href*="promotions/"]'):
        href = urljoin("https://kdlolymp.kz", a["href"].split("?")[0]); box = a
        if href in out: continue
        same = lambda b: len({x["href"].split("?")[0] for x in b.select('a[href*="promotions/"]')}) <= 1
        while box.parent and same(box.parent) and not re.search("остал|заверш", box.get_text()): box = box.parent
        text = " ".join(strings(box)); n = re.search(r"(\d+)\s*(?:дн|день)", text)
        if "заверш" in text or not n or "сельск" in text: continue
        name = max((x for x in strings(box) if not re.search(r"^осталось$|подробнее|^\d+ д", x, re.I)), key=len, default="")
        name = re.sub(r"\s*с \d[\d. ]*(?:[а-я]+ )?по .*$", "", re.sub(r"^(?:Акция \w*|Акция|Новинка)!\s*", "", name)).strip()
        if len(name) < 5: continue
        price = old = None
        if get:
            try:
                t = BeautifulSoup(get(href), "html.parser").get_text(" ").translate(NBSP)
                if m := re.search(r"(\d[\d ]{3,}) ₸ вместо (\d[\d ]{3,}) ₸", t): price, old = money(m[1]), money(m[2])
            except Exception as e: print("олимп:", repr(e)[:80])
        pc = re.search(r"(\d{1,2})\s?%", name)
        if not price and not pc: continue
        out[href] = deal(dict(name="Олимп"), dict(url=href, date=today, photo=None), kind="service", cat="health", city="Астана", title=re.sub(r'"([^"]+)"', r"«\1»", name),
                         shop="Лаборатория «Олимп»", text="", price=price, old=old, badge=f"−{round(100 - price * 100 / old)}%" if price else f"−{pc[1]}%",
                         end=today + dt.timedelta(int(n[1])), key="olymp|" + href)
    return list(out.values())

def parse_invivo(html, today):
    out = []
    for a in BeautifulSoup(html, "html.parser").select("article"):
        s = [x.translate(NBSP) for x in strings(a)]; text = re.sub(r"\|\s*₸", " ₸", "|".join(s))
        if "Экономия" not in text: continue
        p = [money(x) for x in re.findall(r"(\d[\d ]*) ₸", text)]
        if len(p) < 3 or p[-1] >= p[-2]: continue
        n = re.search(r"\d+ анализ\w*", text); l = a.find("a", href=True)
        out.append(deal(dict(name="Invivo"), dict(url=urljoin("https://invivo.kz", l["href"]) if l else "https://invivo.kz/ru/astana/", date=today, photo=None), kind="service", cat="health", city="Астана",
                        title=clean(s[0]), shop="Лаборатория Invivo", text=n[0] if n else "", price=p[-1], old=p[-2], badge=f"−{round(100 - p[-1] * 100 / p[-2])}%", key="invivo|" + s[0]))
    return out

def parse_32top(html, today):
    text = "\n".join(strings(BeautifulSoup(html, "html.parser"))).translate(NBSP).split("Клиники, предоставляющие акции")[0]
    parts, out, per = re.split(r"(Предложение ограничено|Действует до \d\d\.\d\d\.\d{4})", text), [], {}
    for when, b in zip(parts[1::2], parts[2::2]):
        lines = [l.strip() for l in b.split("\n") if l.strip()]
        addr = next((l for l in lines if re.match(r"(?:ул\.|пр-т|пр\.|мкр|ш\.)", l)), "")
        clinic = next((l for l in lines if re.search(r"^(?:Стоматологи|Современная стом|Сеть стом|Центр гнат|Детская стом)", l)), "")
        if not clinic or not lines or re.search("ЕНПФ|купон|наркоз|рожден", lines[0], re.I): continue
        head = b.split("Показать телефон")[0]
        p = [money(x) for x in re.findall(r"(?m)^(\d[\d ]{3,})\s*(?:₸|тг)\s*$", re.sub(r"\n(₸|тг)(?=\n)", r" \1", head))]
        pc = re.search(r"(\d{1,2})\s?%", head)
        price, old = (p[-1], p[-2]) if len(p) > 1 and p[-1] < p[-2] else (None, None)
        if not price and not pc: continue
        brand = re.search(r"([A-ZА-ЯҚӘІҢҒҮҰӨҺ0-9][A-ZА-ЯҚӘІҢҒҮҰӨҺ0-9 ]{3,}[A-ZА-ЯҚӘІҢҒҮҰӨҺ0-9])", clinic); brand = brand[1] if brand else clinic
        per[brand] = per.get(brand, 0) + 1
        if per[brand] > 3: continue
        title = re.sub(r"\s*(?:за|от)\s*\d[\d ]*\s*(?:тг|₸|тенге).*$|!+$|\s*\d{1,2}\s?%\s*скидка$", "", lines[0]).strip()
        title = re.sub(r"^Скидка на все виды имплантации и зубных коронок", "Имплантация и коронки", title)
        title = re.sub(r"^(?:Скидка \d+% на|Скидка на|На)\s+(?:все виды\s+)?", "", re.sub(r"\s+со скидкой$", "", title)); title = title[:1].upper() + title[1:]
        end = dt.date(*map(int, reversed(when[-10:].split(".")))) if when.startswith("Дей") else None
        out.append(deal(dict(name="32top"), dict(url="https://www.32top.kz/astana/discount/", date=today, photo=None), kind="service", cat="health", sub="dent", city="Астана", title=title,
                        shop=brand.title() if brand.isupper() else brand, addr=addr, text="", price=price, old=old, badge=f"−{round(100 - price * 100 / old)}%" if price else f"−{pc[1]}%",
                        end=end, key="32top|" + clinic + lines[0]))
    return out[:16]

QR_SHELF = {"vverh": "outer", "golovnoy-ubor": "warm", "hudi": "warm", "svitshot": "warm", "sumka": "bags"}
def wear_shelf(t):
    return next((k for k, rx in (("outer", r"куртк|пухов|пальто|парка|плащ|жилет|дублен|бомбер|шуба|тренч"), ("sneakers", r"кроссов|кеды|слипон"), ("boots", r"ботин|сапог|ботильон|туфл|лофер|балет|угги|босонож|сандал|обувь|мокасин|полусапо|челси|дутик|валенк"),
        ("bags", r"сумк|рюкзак|клатч|портфель|шоппер"), ("warm", r"свитер|джемпер|худи|толстовк|свитшот|кардиган|водолазк|пуловер|флис|шапк|шарф|варежк|перчатк")) if re.search(rx, t, re.I)), "base")

def top_wear(items, per_shelf=6, per_word=3):
    """Самые большие скидки, но не десять одинаковых вещей подряд."""
    n, res = {}, []
    for x in sorted(items, key=lambda x: x["price"] / x["old"]):
        w, k = x["title"].lower().split()[0], x["sub"]
        if x["price"] > x["old"] * .8 or n.get(k, 0) >= per_shelf or n.get((w, x["who"]), 0) >= per_word or n.get(x["title"].lower()): continue
        n[k] = n.get(k, 0) + 1; n[w, x["who"]] = n.get((w, x["who"]), 0) + 1; n[x["title"].lower()] = 1; res.append(x)
    return res

def wear_deals(name, items, today):
    return [deal(dict(name=name), dict(url=x["url"], date=today, photo=x["photo"]), kind="product", cat="clothes", sub=x["sub"], title=cut(x["title"], 80), shop=name, addr=x["who"], text="",
                 price=x["price"], old=x["old"], badge=f"−{round(100 - x['price'] * 100 / x['old'])}%", key=name + "|" + x["url"]) for x in items]

def kimex_cards(html, who):
    out = {}
    for pr in BeautifulSoup(html, "html.parser").select(".card__price"):
        old, now = [e for e in pr.select(".card__price--old") if "none" not in e.get("style", "")], pr.select_one(".price-current")
        if not old or not now or not re.search(r"\d", now.get_text()): continue
        box = pr
        while box.parent and len(box.parent.select(".card__price")) == 1: box = box.parent
        a = next((x for x in box.find_all("a", href=True) if x["href"].startswith("/catalog/")), None)
        js = " ".join(x.get_text() for x in box.find_all("script")); nm = re.search(r"'PRODUCT':\{'ID':'\d+','NAME':'([^']+)'", js); im = re.search(r"/upload/[^'\"\s)]+?\.(?:webp|jpe?g|png)", str(box))
        name = nm[1] if nm else next((i.get("alt") or i.get("title") for i in box.find_all("img") if i.get("alt") or i.get("title")), a.get_text(" ", strip=True) if a else "")
        name = re.sub(r"\s*фото №.*$", "", name).split("/")[-1].strip()        # «аяқ киім/угги Tamaris фото № 1 интернет-магазин»
        if not a or len(name) < 4: continue
        u = urljoin("https://kimex.kz", a["href"].split("?")[0])
        out[u] = dict(url=u, title=clean(name[:1].upper() + name[1:]), price=money(now.get_text()), old=money(old[0].get_text()), photo=im and urljoin("https://kimex.kz", im[0]), who=who, sub=wear_shelf(name))
    return list(out.values())

def parse_kimex(html, today, get):
    items = kimex_cards(html, "для женщин")
    for u, who in (("zhenskoe/sale/?PAGEN_1=2", "для женщин"), ("muzhskoe/sale/", "для мужчин"), ("muzhskoe/sale/?PAGEN_1=2", "для мужчин")):
        try: time.sleep(1); items += kimex_cards(get("https://kimex.kz/catalog/" + u), who)
        except Exception as e: print("kimex:", u, repr(e)[:80])
    return wear_deals("Kimex", top_wear(items, 6, 5), today)

def parse_decathlon(text, today, get):
    pages = [(text, "для женщин")]
    for h, who in (("rasprodazha-muzhskie", "для мужчин"), ("rasprodazha-deti", "детям")):
        try: time.sleep(1); pages.append((get(f"https://decathlon.kz/collections/{h}/products.json?limit=250"), who))
        except Exception as e: print("decathlon:", h, repr(e)[:80])
    items = {}
    for t, who in pages:
        for p in json.loads(t).get("products", []):
            v = [(float(x["price"]), float(x["compare_at_price"] or 0)) for x in p["variants"] if x.get("available")]     # только то, что есть в наличии
            if not v or v[0][1] <= v[0][0] or not re.search(r"[а-я]{4}", p["title"], re.I) or re.search(r"чехол|ремень для|мяч", p["title"], re.I): continue
            u = "https://decathlon.kz/products/" + p["handle"]; name = p["title"].capitalize() if p["title"].isupper() else p["title"]
            items.setdefault(u, dict(url=u, title=clean(name), price=int(v[0][0]), old=int(v[0][1]), photo=p["images"][0]["src"] if p["images"] else None, who=who, sub=wear_shelf(name + " " + (p.get("product_type") or ""))))
    return wear_deals("Decathlon", top_wear(items.values()), today)

def parse_qazaq(html, today, get):
    """Qazaq Republic: магазины есть в MEGA Silk Way и Хан Шатыре."""
    out, per = {}, {}
    for c in ("futbolka", "rubashka", "svitshot", "hudi", "vverh", "niz"):       # на странице 20 вещей, остальное - по категориям
        try: time.sleep(.5); html += get(f"https://qazaqrepublic.com/ru/shop/{c}?filter%5BonSale%5D=true")
        except Exception as e: print("qazaq:", c, repr(e)[:80])
    for a in BeautifulSoup(html, "html.parser").select('a[href*="/shop/"]'):
        m = re.search(r"/shop/([\w-]+)/[^/?]+-\d+$", a["href"]); s = [x.translate(NBSP) for x in strings(a)]
        prices = [money(x) for x in re.findall(r"(\d[\d ]*)₸", re.sub(r"\|?\s*₸", "₸", "|".join(s)))]
        names = [x for x in s if not re.search(r"₸|^[\d\s%−-]+$|новинка|product_new|favorites", x, re.I)]
        if not m or len(prices) < 2 or not names or min(prices) > max(prices) * .86: continue
        out.setdefault(urljoin("https://qazaqrepublic.com", a["href"]), (m[1], max(names, key=len), min(prices), max(prices)))
    res = []
    for url, (kind, name, price, old) in sorted(out.items(), key=lambda x: x[1][2] / x[1][3]):
        per[kind] = per.get(kind, 0) + 1
        if per[kind] > 4 or len(res) >= 16: continue
        photo = None
        try:
            time.sleep(.4); t = BeautifulSoup(get(url), "html.parser").find("meta", property="og:image"); photo = urljoin(url, t["content"]) if t and t.get("content") else None
        except Exception as e: print("qazaq фото:", url, repr(e)[:80])
        res.append(deal(dict(name="Qazaq Republic"), dict(url=url, date=today, photo=photo), kind="product", cat="clothes", sub=QR_SHELF.get(kind, "base"), title=cut(name[:1].upper() + name[1:].lower(), 80),
                        shop="Qazaq Republic", addr="MEGA Silk Way, Хан Шатыр", text="", price=price, old=old, badge=f"−{round(100 - price * 100 / old)}%", key="qr|" + url))
    return res

def mall_news(html, today, name, base, path):
    """Афиша торгового центра: берём только распродажи, без розыгрышей и ресторанов."""
    out = {}
    for a in BeautifulSoup(html, "html.parser").select(f'a[href*="{path}"]'):
        url = urljoin(base, a["href"].split("?")[0]); t = re.sub(r"^\d\d\.\d\d\s*-\s*\d\d\.\d\d\s*", "", " ".join(strings(a)))
        if len(t) < 12 or url in out or re.search(JUNK, t, re.I) or not re.search(r"распродаж|скидк|\bsale\b|black friday|ч[её]рн\w+ пятниц", t, re.I): continue
        if re.search(r"ресторан|фуд-?корт|кинотеатр", t, re.I) and not re.search("одежд|обув|магазин", t, re.I): continue
        end = find_end(" ".join(strings(a)), today)
        if end and end < today: continue
        out[url] = deal(dict(name=name), dict(url=url, date=today, photo=None), cat="clothes", city="Астана", title=name, mall=name, text=cut(t, 190), badge=badge(t), end=end, key="mall|" + url)
    return list(out.values())
def parse_asiapark(html, today): return mall_news(html, today, "Asia Park", "https://astana.asiapark.kz", "/events/")
def parse_khanshatyr(html, today): return mall_news(html, today, "Хан Шатыр", "https://www.khanshatyr.com", "/ru/news/")

def fetch_web(today):
    import requests, urllib.robotparser
    got = {}
    def get(u):
        q = requests.get(u, headers={"User-Agent": UA, "Accept-Language": "ru"}, timeout=40); q.raise_for_status(); return q.text
    for w, parse in zip(WEB, (parse_wolt, parse_foodsave, parse_magnum, parse_europharma, parse_olymp, parse_invivo, parse_32top, parse_kimex, parse_decathlon, parse_qazaq, parse_asiapark, parse_khanshatyr)):
        try:
            rp = urllib.robotparser.RobotFileParser()
            rb = requests.get(urljoin(w["url"], "/robots.txt"), headers={"User-Agent": UA}, timeout=20)
            if rb.status_code >= 500: raise RuntimeError("robots.txt не отвечает")
            rp.parse(rb.text.splitlines() if rb.ok else [])      # файла нет - ограничений нет
            if not rp.can_fetch(UA, w["url"]): raise RuntimeError("закрыто в robots.txt")
            text = get(w["url"])
            for n in range(2, w.get("pages", 1) + 1): time.sleep(1); text += get(f"{w['url']}&page={n}")
            got[w["name"]] = parse(text, today, get) if parse in (parse_olymp, parse_kimex, parse_decathlon, parse_qazaq) else parse(text, today)
        except Exception as e: print("сайт недоступен:", w["name"], repr(e)[:200]); got[w["name"]] = []
        print(w["name"], len(got[w["name"]]))
    return got

def load_photos(deals):
    """Уменьшенные фото рядом с сайтом: чужие ссылки на картинки быстро протухают."""
    import io, requests, concurrent.futures as cf
    try: from PIL import Image
    except ImportError:
        try:
            import subprocess; subprocess.run([sys.executable, "-m", "pip", "install", "-q", "pillow"], check=True)
            from PIL import Image
        except Exception: Image = None
    folder = ROOT / "site" / "img"; folder.mkdir(exist_ok=True)
    def one(d):
        d["img"] = None
        if not d.get("photo"): return
        try:
            u = d["photo"] + ("?w=600" if "imageproxy.wolt.com" in d["photo"] and "?" not in d["photo"] else "")
            r = requests.get(u, headers={"User-Agent": UA}, timeout=20); r.raise_for_status()
            if not Image:
                ext = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}.get(r.headers.get("content-type", "").split(";")[0])
                if ext and 2000 < len(r.content) < 1_500_000:
                    (folder / f"{d['id']}.{ext}").write_bytes(r.content); d["img"] = f"img/{d['id']}.{ext}"
                return
            im = Image.open(io.BytesIO(r.content)).convert("RGB")
            if min(im.size) < 120: return
            im.thumbnail((480, 480)); im.save(folder / f"{d['id']}.webp", quality=76); d["img"] = f"img/{d['id']}.webp"
        except Exception as e: print("фото:", d["title"], repr(e)[:80])
    with cf.ThreadPoolExecutor(8) as ex: list(ex.map(one, deals))
    print("фото:", sum(bool(d["img"]) for d in deals), "из", len(deals))


PARSERS = dict(hotel=parse_hotel, kaztour=parse_kaztour, country=parse_country, htkz=parse_htkz, list=parse_list, single=parse_single, price=parse_price, charter=parse_charter, tickets=parse_tickets)


def posts_from_html(html):
    out = []
    for m in BeautifulSoup(html, "html.parser").select(".tgme_widget_message"):
        body, tm = m.select_one(".tgme_widget_message_text"), m.select_one("time[datetime]")
        if not body or not tm or not m.get("data-post"): continue
        for br in body.find_all("br"): br.replace_with("\n")
        when = dt.datetime.fromisoformat(tm["datetime"]).astimezone(TZ)
        ph = m.select_one(".tgme_widget_message_photo_wrap, .link_preview_image, .link_preview_right_image, .tgme_widget_message_video_thumb")
        ph = re.search(r"url\(['\"]?(https?:[^'\")]+)", ph.get("style", "")) if ph else None
        out.append(dict(photo=ph and ph[1], url="https://t.me/" + m["data-post"], num=int(m["data-post"].split("/")[1]), date=when.date(), text=body.get_text()))
    return out

def fetch_wear(ch):
    """Посты про одежду редкие и уходят с первой страницы - достаём их поиском по каналу."""
    import requests
    got = {}
    for q in ("одежда", "обувь", "распродажа", "ТРЦ"):
        try:
            r = requests.get(f"https://t.me/s/{ch}", params={"q": q}, timeout=25, headers={"User-Agent": "Mozilla/5.0 (compatible; skidki-astana/1.0)"}); r.raise_for_status()
            for p in posts_from_html(r.text):
                if re.search(WEAR_RX + r"|\bТРЦ\b", p["text"], re.I): got[p["url"]] = p
        except Exception as e: print("поиск", ch, q, repr(e)[:80])
        time.sleep(1)
    return list(got.values())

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
                if d["kind"] in ("ticket", "country"): keep = ttl_end(d, 3)   # цены на билеты живут недолго
                elif d["kind"] == "tour": keep = ttl_end(d, 5)
                elif d.get("checked"): keep = ttl_end(d, 3)
                elif d["end"]: keep = d["end"]
                else: keep = ttl_end(d, 30 if d.get("often") else 14)
                if d["end"]: keep = min(keep, d["end"])
                if keep < today.isoformat() or (today - dt.date.fromisoformat(d["posted"])).days > 60: continue
                prev = best.get(d["id"])
                if not prev or d["posted"] >= prev["posted"]: best[d["id"]] = d
    routes = {}                                     # один маршрут у трёх агентств - оставляем дешевле
    for d in [d for d in best.values() if d["kind"] == "ticket"]:
        k = (d["dest"], d["back"])
        if k in routes and routes[k]["price"] <= d["price"]: best.pop(d["id"])
        else:
            if k in routes: best.pop(routes[k]["id"])
            routes[k] = d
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

def brand_sales(today, path=ROOT / "brands.json"):
    """Бренды, чьи сайты не пускают робота. Проверены вручную, после даты until карточка исчезает сама."""
    if not path.exists(): return []
    out = []
    for b in json.loads(path.read_text("utf8")):
        if b["until"] < today.isoformat(): continue
        out.append(dict(kind="brand", cat="clothes", city="Астана", title=b["title"], text=b["text"], badge=b["badge"], end=b.get("end"), checked_on=b["checked"], mall=b["mall"], promo=None, old=None, photo=None,
                        source=b["title"], url=b["url"], posted=b["checked"], first=b["checked"], id=hashlib.sha1(("brand|" + b["title"]).encode()).hexdigest()[:10]))
    return out

def main():
    now = dt.datetime.now(TZ)
    old = json.loads(OUT.read_text("utf8")) if OUT.exists() else {}
    posts, status = {}, []
    for s in SOURCES:
        try:
            posts[s["ch"]] = fetch(s["ch"], s.get("pages", 1)); ok = bool(posts[s["ch"]])
            if s.get("wear"):
                have = {p["url"] for p in posts[s["ch"]]}
                posts[s["ch"]] += [p for p in fetch_wear(s["ch"]) if p["url"] not in have]
        except Exception as e:
            print("источник недоступен:", s["ch"], repr(e)); ok = False
        status.append(dict(name=s["name"], url="https://t.me/" + s["ch"], ok=ok))
        print(s["ch"], len(posts.get(s["ch"], [])), "постов")
    deals = collect(posts, now.date(), old)
    web = fetch_web(now.date()); first = {d["id"]: d["first"] for d in old.get("deals", [])}
    for w in WEB:
        status.append(dict(name=w["name"], url=w.get("site", w["url"]), ok=bool(web[w["name"]])))
        for d in web[w["name"]]: d["first"] = first.get(d["id"], d["posted"]); deals.append(d)
    deals += brand_sales(now.date())
    # источник временно упал - не теряем его ещё живые акции
    dead, ids = {s["name"] for s in status if not s["ok"]}, {d["id"] for d in deals}
    deals += [d for d in old.get("deals", []) if d["source"] in dead and d["id"] not in ids
              and (d["end"] or ttl_end(d, 1 if d.get("kind") in ("venue", "product", "service") else 14)) >= now.date().isoformat() and "kind" in d]
    if all(not s["ok"] for s in status) or not deals:
        sys.exit("Ничего не собрано - оставляю прошлую версию")
    load_photos(deals)
    OUT.write_text(json.dumps(dict(updated=now.isoformat(timespec="minutes"), sources=status, deals=deals), ensure_ascii=False, indent=1), "utf8")
    print("акций:", len(deals))

if __name__ == "__main__": main()
