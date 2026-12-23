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
if __name__ == "__main__": unittest.main()
