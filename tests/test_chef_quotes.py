import re
import unittest
from collections import Counter
from urllib.parse import urlsplit

from app.web.chef_quotes import CHEF_GREETINGS, SOURCES


class ChefQuoteTests(unittest.TestCase):
    def test_greetings_are_short_distinct_and_credited(self):
        self.assertGreaterEqual(len(CHEF_GREETINGS), 90)
        self.assertLessEqual(len(CHEF_GREETINGS), 110)
        titles = [" ".join((lead, ending)) for lead, ending, _ in CHEF_GREETINGS]
        self.assertEqual(len(set(titles)), len(titles))
        self.assertLessEqual(max(map(len, titles)), 112)
        self.assertTrue(all(lead and ending and author for lead, ending, author in CHEF_GREETINGS))
        names = Counter(author for _, _, author in CHEF_GREETINGS)
        self.assertGreaterEqual(len(names), 20)
        for writer in ("Melissa Clark", "David Tanis", "Eric Kim", "Yewande Komolafe"):
            self.assertIn(writer, names)

    def test_excerpts_point_to_distinct_sources_and_stay_short(self):
        urls = [url for _, url, _ in SOURCES]
        self.assertEqual(len(set(urls)), len(urls))
        for _, url, excerpts in SOURCES:
            with self.subTest(url=url):
                location = urlsplit(url)
                self.assertEqual(location.scheme, "https")
                self.assertTrue(location.netloc and location.path)
                self.assertLessEqual(sum(len(re.findall(r"\b[\w’'-]+\b", text)) for text in excerpts), 25)
