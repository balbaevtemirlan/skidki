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
        for t in ("Kinopark", "Dodo pizza", "Punto Gelato", "Sana doner", "Coffee boom", "Хачапури Тетушки Марико", "Marwin.kz", "Детский мир", "Qazaq Republic", "Freedom Travel"):
            self.assertNotIn(t, self.by)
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
        self.assertEqual(self.by["Астана ⇄ Шарм-эль-Шейх"][0]["price"], 219000)
        self.assertEqual(self.by["Астана → Фукуок"][0]["price"], 155000)
        self.assertEqual(self.by["Астана → Стокгольм"][0]["price"], 34889)
        self.assertEqual(self.by["Астана ⇄ Урумчи"][0]["price"], 84496)
    def test_price_threshold(self):
        self.assertEqual(sum("Acer" in x["title"] for x in self.d), 1)
if __name__ == "__main__": unittest.main()
