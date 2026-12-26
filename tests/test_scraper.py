import datetime as dt, html, pathlib, re, sys, unittest
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
import scraper as s

def load():
    out = {}
    for b in re.split(r"(?m)^#### ", (pathlib.Path(__file__).parent / "posts.txt").read_text("utf8"))[1:]:
        head, body = b.split("\n", 1); ref, when = head.split()
        page = f'<div class="tgme_widget_message" data-post="{ref}"><div class="tgme_widget_message_text">{html.escape(body.strip()).replace(chr(10), "<br/>")}</div><time datetime="{when}:00+00:00"></time></div>'
        out.setdefault(ref.split("/")[0], []).extend(s.posts_from_html(page))
    return out

class T(unittest.TestCase):
    @classmethod
    def setUpClass(c):
        c.d = s.collect(load(), dt.date(2026, 12, 23)); c.by = {}
        for x in c.d: c.by.setdefault(x["title"], []).append(x)
    def test_expired_gone(self):
        for t in ("Kinopark", "Punto Gelato", "Sana doner", "Coffee boom", "Хачапури Тетушки Марико", "Marwin.kz", "Детский мир", "Qazaq Republic", "Freedom Travel"):
            self.assertNotIn(t, self.by)
        self.assertNotIn("S35", [x["promo"] for x in self.d])
    def test_junk_gone(self):
        s_ = " ".join(x["title"] + x["text"] for x in self.d)
        for w in ("GAYA", "Плинко", "колесо", "Актау", "Lego", "Как выбрать"): self.assertNotIn(w, s_)
    def test_dates(self):
        self.assertEqual(self.by["Espresso Day"][0]["end"], "2026-12-31")
        self.assertEqual(self.by["Kaspi"][0]["end"], "2027-01-31")
        self.assertEqual(self.by["Halyk travel"][0]["end"], "2026-12-31")
        self.assertIsNone(self.by["Cult"][0]["end"])
    def test_promo(self):
        g = {x["promo"] for x in self.by["Золотое яблоко"]}; self.assertIn("FORME30", g)
        self.assertTrue(any(x["promo"] == "KUN660983" for x in self.d))
    def test_flights(self):
        self.assertEqual(self.by["Астана ⇄ Дубай"][0]["price"], 212000)
        self.assertEqual(self.by["Астана → Шарм-эль-Шейх"][0]["price"], 96000)
        self.assertEqual([x["price"] for x in self.by["Астана ⇄ Шарм-эль-Шейх"]], [180000])   # дешевле у HT.KZ
        self.assertEqual([x["price"] for x in self.by["Астана → Пхукет"]], [78000])
        self.assertEqual(self.by["Астана → Фукуок"][0]["price"], 155000)
        self.assertEqual(self.by["Астана → Стокгольм"][0]["price"], 34889)
        self.assertEqual(self.by["Астана ⇄ Урумчи"][0]["price"], 84496)
    def test_tours(self):
        h = self.by["Rehana Sharm Resort Aqua Park & Spa"][0]
        self.assertEqual((h["price"], h["old"], h["stars"], h["badge"]), (706500, 1177501, 4, "−40%"))
        self.assertNotIn("The Heritage Pattaya Beach Resort", self.by); self.assertNotIn("Nap Patong", self.by)
        self.assertEqual(self.by["Safir Sharm Waterfalls Resort"][0]["price"], 841544)
        self.assertEqual(self.by["ОАЭ"][0]["price"], 342841); self.assertEqual(self.by["Таиланд"][0]["price"], 969959)
        self.assertNotIn("Мальдивы", self.by)
    def test_wolt(self):
        card = lambda slug, *s: f'<div><div><a aria-hidden="true" href="/ru/kaz/nur-sultan/restaurant/{slug}?x=1"><img src="https://imageproxy.wolt.com/a"><noscript>x</noscript></a><span>{"</span><span>".join(s)}</span></div></div>'
        d = s.parse_wolt("<main>" + card("a", "-20% на блюда", "Durum", "Вкусный durum", "25-35", "мин", "0 KZT", "8.4") + card("b", "Скидка 40% (макс. 2 900 KZT)", "Frito", "8.4") + card("c", "-40% на блюда", "Окадзаки", "Суши и не только", "8.8") + "</main>", dt.date(2026, 12, 23))
        self.assertEqual([(x["title"], x["badge"], x["rate"], x["text"]) for x in d], [("Окадзаки", "−40%", "8.8", "Суши и не только"), ("Durum", "−20%", "8.4", "Вкусный durum")])
    def test_foodsave(self):
        ld = '{"itemListElement":[{"item":{"name":"Royalty Coffee | Сыганак 3","address":{"streetAddress":"Улица Сыганак, 3"},"url":"https://foodsave.kz/restaurant/7","image":"https://foodsave.kz/u.jpg"}}]}'
        a = lambda *x: "<article><img src='/_next/image?url=a'><p>" + "</p><p>".join(x) + "</p></article>"
        d = s.parse_foodsave(f'<script type="application/ld+json">{ld}</script>' + a("1 шт", "Royalty Coffee |", "Сыганак 3", "Бокс №5", "2 150 ₸", "1 075 ₸") + a("1 шт", "Berry", "Клубника за 1100 тг", "1 100 ₸", "1 100 ₸"), dt.date(2026, 12, 23))
        self.assertEqual([(x["title"], x["shop"], x["addr"], x["price"], x["old"], x["url"]) for x in d], [("Бокс №5", "Royalty Coffee", "Улица Сыганак, 3", 1075, 2150, "https://foodsave.kz/restaurant/7")])
    def test_price_threshold(self):
        self.assertEqual(sum("Acer" in x["title"] for x in self.d), 1)

class Web(unittest.TestCase):
    D = dt.date(2026, 12, 23)
    def test_magnum(self):
        import json
        j = [dict(name="ГОРОШЕК «BONDUELLE» ЗЕЛЕНЫЙ 425 МЛ", start_price=1049, final_price=649, action_end="2026-12-23", image="/uploads/a.jpg"),
             dict(name="ГРУДИНКА ГОВЯДИНА КГ", start_price=None, final_price=3990, action_end="2027-01-08", image=None),
             dict(name="ЙОГУРТ «EPICA» ГРЕЧЕСКИЙ 130 ГР", start_price=495, final_price=359, action_end="2026-12-23", image=None)]
        d = s.parse_magnum(json.dumps(j), self.D)
        self.assertEqual([(x["title"], x["badge"], x["sub"], x["end"]) for x in d], [("Горошек «Bonduelle» зеленый 425 мл", "−38%", "grocery", "2026-12-23"), ("Йогурт «Epica» греческий 130 г", "−27%", "milk", "2026-12-23")])
        self.assertEqual(d[0]["photo"], "https://magnum.kz:1337/uploads/a.jpg")
    def test_shelves(self):
        for n, g in {"БАНАН КГ": "fruit", "НАПИТОК «PIKO» АПЕЛЬСИН 1 Л": "drink", "СЫР «ЛАМБЕР» 50% КГ": "milk", "ЯЙЦО «KINDER СЮРПРИЗ» 20 Г": "sweet", "КУРЫ ГРИЛЬ КГ": "ready", "АПЕЛЬСИН КИТАЙ КГ": "fruit",
                     "ТУШКА ЦЫПЛЕНКА БРОЙЛЕРА КГ": "meat", "ПОРОШОК СТИРАЛЬНЫЙ «PERSIL» 3 КГ": "home", "МУКА «ЦЕСНА» 5 КГ": "grocery", "ОГУРЦЫ МАРИНОВАННЫЕ «KUNDE» 1 Л": "grocery", "ПРИПРАВА «MAGGI» ДЛЯ НЕЖНОЙ КУРИЦЫ": "grocery"}.items():
            self.assertEqual(s.shelf(n), g, n)
    def test_europharma(self):
        c = lambda pc, n, a, b, o: f'<div class="c"><span>{pc}%</span><span>0-0-4</span><a href="/tovar-{len(n)}"><img src="/i.jpg"></a><a href="/tovar-{len(n)}">{n}</a><p>Производитель: X</p><p>{a} ₸ с учётом кешбэка</p><b>{b} ₸</b> <s>{o} ₸</s></div>'
        d = s.parse_europharma("<main>" + c(31, "Baby Planet 8619/1 Поильник-непроливайка", "2 493", "2 570", "3705") + c(20, "Но-шпа 40 мг № 24 табл", "1", "3 000", "4000") + "</main>", self.D)
        self.assertEqual([(x["title"], x["price"], x["old"], x["badge"]) for x in d], [("Baby Planet 8619/1 Поильник-непроливайка", 2570, 3705, "−31%")])
    def test_olymp(self):
        c = lambda h, t, l: f'<div><a href="/promotions/{h}"><img src="/media/a.jpg"></a><div><h3>{t}</h3><p>{l}</p><a href="/promotions/{h}">Подробнее</a></div></div>'
        h = "<main>" + c("a", 'Акция декабря! Профиль "Обследование печени" с 1 по 31 декабря 2026 года', "<b>8 дней</b> осталось") + c("b", "Скидка 15% в процедурных кабинетах", "<b>8 дней</b> осталось") + c("c", "Акция! Аллергодиагностика со скидкой 30%", "Акция завершена") + "</main>"
        d = s.parse_olymp(h, self.D, lambda u: "15 660 ₸ вместо 22 360 ₸" if u.endswith("/a") else "")
        self.assertEqual([(x["title"], x["badge"], x["price"], x["end"]) for x in d], [("Профиль «Обследование печени»", "−30%", 15660, "2026-12-31"), ("Скидка 15% в процедурных кабинетах", "−15%", None, "2026-12-31")])
    def test_invivo(self):
        d = s.parse_invivo("<article><h3>Почечные пробы</h3><p>3 анализа · 1 рабочий день</p><p>Экономия 1 450 ₸</p><s>5 700 ₸</s><b>4 250 ₸</b></article>", self.D)
        self.assertEqual([(x["title"], x["price"], x["old"], x["text"]) for x in d], [("Почечные пробы", 4250, 5700, "3 анализа")])
    def test_32top(self):
        b = lambda w, *l: "".join(f"<p>{x}</p>" for x in (w, *l))
        h = b("Предложение ограничено", "Виниры за 95000 тг вместо 150000 тг", "Премиальные", "150 000 ₸", "95 000 ₸", "+7 (708)", "Показать телефон", "Стоматологическая клиника BAS DENT (БАС ДЕНТ) на Сарыарке", "5.0", "ул. Сарыарка д. 5, 3 этаж") \
          + b("Действует до 30.09.2027", "Имплантация за 80000тг", "150 000 ₸", "80 000 ₸", "Показать телефон", "Стоматологическая клиника АҚ МАРЖАН", "ул. Аманжолова, д. 28") \
          + b("Предложение ограничено", "Детское лечение", "Скидка", "20%", "Показать телефон", "Сеть стоматологий SAPA DENT (САПА ДЕНТ) на Улы Дала", "пр-т Улы Дала, д. 31") + b("Клиники, предоставляющие акции в Астане")
        d = s.parse_32top(h, self.D)
        self.assertEqual([(x["title"], x["shop"], x["price"], x["badge"], x["end"]) for x in d], [("Виниры", "Bas Dent", 95000, "−37%", None), ("Имплантация", "Ақ Маржан", 80000, "−47%", "2027-09-30"), ("Детское лечение", "Sapa Dent", None, "−20%", None)])
    def test_kimex(self):
        c = lambda i, n, new, old, hid="": f'<div class="card"><a href="/catalog/zhenskoe/obuv/{i}/"><img src="/upload/iblock/{i}.webp"></a><span class="card__price">{hid}<span class="card__price--old">{old} ₸</span> <span class="price-current"> {new} ₸ </span></span><script>x({{\'PRODUCT\':{{\'ID\':\'{i}\',\'NAME\':\'{n}\'}}}})</script></div>'
        h = "<main>" + c(1, "аяқ киім/туфли Tamaris фото № 1 интернет-магазин", "26 495", "52 990") + c(2, "Пуховик Geox", "13 795", "45990", '<span class="card__price--old" style="display: none;"> 13 795 ₸ </span>') + "</main>"
        s.time.sleep = lambda *_: None
        d = s.parse_kimex(h, self.D, lambda u: "<main></main>")
        self.assertEqual([(x["title"], x["price"], x["old"], x["badge"], x["sub"], x["addr"], x["photo"]) for x in d], [("Пуховик Geox", 13795, 45990, "−70%", "outer", "для женщин", "https://kimex.kz/upload/iblock/2.webp"), ("Туфли Tamaris", 26495, 52990, "−50%", "boots", "для женщин", "https://kimex.kz/upload/iblock/1.webp")])
    def test_decathlon(self):
        import json
        p = lambda t, a, o, ok, k: dict(title=t, handle="h" + t[:3], product_type=k, images=[dict(src="https://cdn/a.jpg")], variants=[dict(price=a, compare_at_price=o, available=ok)])
        s.time.sleep = lambda *_: None
        d = s.parse_decathlon(json.dumps(dict(products=[p("КУРТКА ГОРНОЛЫЖНАЯ", "20720.00", "48900.00", True, "Куртка"), p("Жилет для бега", "14400.00", "24900.00", False, "Жилет")])), self.D, lambda u: '{"products":[]}')
        self.assertEqual([(x["title"], x["price"], x["badge"], x["sub"]) for x in d], [("Куртка горнолыжная", 20720, "−58%", "outer")])
    def test_qazaq(self):
        c = lambda u, n, a, b: f'<a href="/ru/shop/{u}"><p>Новинка</p><p>20%</p><img alt="{n}"><p>{n}</p><p>{a}₸</p><del>{b}₸</del></a>'
        h = c("vverh/kurtka-puffer-siniy-1238342", "КУРТКА PUFFER МОРСКОЙ СИНИЙ", 39990, 49990) + c("vverh/kurtka-long-seraya-1238345", "КУРТКА LONG СЕРАЯ", 53990, 59990) + c("futbolka/futbolka-sandwich-belaya-1420375", "футболка sandwich белая", 8390, 13990)
        s.time.sleep = lambda *_: None
        d = s.parse_qazaq(h + h, self.D, lambda u: "" if "filter" in u else '<meta property="og:image" content="/a.jpg">')
        self.assertEqual([(x["title"], x["price"], x["old"], x["badge"], x["sub"], x["photo"]) for x in d], [("Футболка sandwich белая", 8390, 13990, "−40%", "base", "https://qazaqrepublic.com/a.jpg"), ("Куртка puffer морской синий", 39990, 49990, "−20%", "outer", "https://qazaqrepublic.com/a.jpg")])
    def test_malls(self):
        h = '<a href="/ru/events/osennyaya-rasprodazha/"><p>01.10 - 31.10</p><p>Осенняя распродажа в Asia Park</p><p>до -80% скидки в любимых магазинах одежды, обуви. Самое время обновиться, только до 31 декабря</p></a><a href="/ru/events/restorannaya/">Ресторанная галерея — скидки до 31 декабря!</a><a href="/ru/events/foodcourt/">Фуд-корт в новом формате!</a>'
        d = s.parse_asiapark(h, dt.date(2026, 12, 26))
        self.assertEqual([(x["title"], x["badge"], x["end"], x["cat"], x["mall"]) for x in d], [("Asia Park", "до −80%", "2026-12-31", "clothes", "Asia Park")])
        self.assertEqual(s.parse_asiapark(h, dt.date(2027, 1, 2)), [])
        self.assertEqual(s.parse_khanshatyr('<a href="/ru/news/juldeli-shopping">Супер Акция «Juldeli Shopping» розыгрыш, скидки</a>', self.D), [])
    def test_wear_posts(self):
        P = lambda n, t: dict(photo=None, url=f"https://t.me/morepodeshevle/{n}", num=n, date=dt.date(2026, 12, 20), text=t)
        got = s.collect({"morepodeshevle": [P(1, "Новогодняя распродажа в Zara и H&M, ТРЦ MEGA Silk Way и Хан Шатыр\nСкидки до 50% до 10 января"), P(2, "H&M продолжает распродажу в женском отделе, это в Апорте. -50% -70%"),
            P(3, "С 20 по 30 декабря в Детском мире действует акция 3 по цене 2-х на одежду"), P(4, "Повышенные бонусы в Alatau City Bank: одежда и обувь 3% → 6%"), P(5, "Скидки к Наурызу в LC Waikiki до 40% на детскую одежду")]}, dt.date(2026, 12, 23))
        w = {x["url"][-1]: x for x in got if x["cat"] == "clothes"}
        self.assertEqual(set(w), {"1", "3", "5"})
        self.assertEqual((w["1"]["mall"], w["1"]["badge"], w["1"]["end"]), ("MEGA Silk Way, Хан Шатыр", "до −50%", "2027-01-10")); self.assertEqual(w["3"]["badge"], "3=2")
    def test_brands(self):
        self.assertEqual([x["title"] for x in s.brand_sales(dt.date(2026, 12, 26))], ["Zara", "Massimo Dutti", "The North Face", "Intertop", "Avrora"])
        self.assertEqual([x["title"] for x in s.brand_sales(dt.date(2027, 2, 1))], ["Massimo Dutti", "Avrora"])
