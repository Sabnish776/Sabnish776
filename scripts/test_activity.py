"""Offline checks for the GitHub profile and calendar generator."""
import re
import unittest
from datetime import date, timedelta
from pathlib import Path
from xml.etree import ElementTree

import activity

ROOT = Path(__file__).resolve().parents[1]


def example_grid(counts):
    # The production parser should work in GitHub's weekday-major DOM order.
    yield f'<h2>{sum(counts):,} contributions in the last year</h2>'
    for weekday in range(7):
        for i in range(weekday, len(counts), 7):
            count = counts[i]
            day = date(2025, 12, 14) + timedelta(days=i)
            yield f'<td id="d{i}" data-date="{day}" data-level="{min(4, count)}"></td>'
            noun = 'contribution' if count == 1 else 'contributions'
            yield f'<tool-tip for="d{i}">{count or "No"} {noun} on {day}</tool-tip>'


class ProfileTests(unittest.TestCase):
    def test_calendar_and_route(self):
        counts = [0, 1, 0, 2, 0, 0, 4] * 52 + [0, 5]
        html = ''.join(example_grid(counts))
        days = activity.parse_days(html)
        self.assertEqual([d.count for d in days], counts)
        self.assertEqual(activity.longest_streak(days), 1)
        self.assertTrue(all(d.date.weekday() == (i + 6) % 7 for i, d in enumerate(days)))
        points = activity.route(days)
        for a, b in zip(points, points[1:]):
            self.assertTrue(a[0] == b[0] or a[1] == b[1])
        self.assertTrue(all(divmod(i, 7) in points for i, n in enumerate(counts) if n))
        for graphic in (activity.stats(days, 1), activity.calendar_3d(days), activity.snake(days)):
            ElementTree.fromstring(graphic)

    def test_reject_incomplete_or_inconsistent_data(self):
        html = ''.join(example_grid([1] * 365))
        for broken in (html[:200], html.replace('365 contributions', '364 contributions'),
                       html.replace('for="d1"', 'for="bad"')):
            with self.assertRaises(ValueError):
                activity.parse_days(broken)

    def test_empty_calendar(self):
        days = activity.parse_days(''.join(example_grid([0] * 365)))
        for graphic in (activity.stats(days, 1), activity.calendar_3d(days), activity.snake(days)):
            ElementTree.fromstring(graphic)

    def test_self_contained_readme_graphics(self):
        sources = re.findall(r'<img [^>]*src="([^"]+)"', (ROOT / 'README.md').read_text())
        self.assertTrue(sources)
        for src in sources:
            with self.subTest(src=src):
                self.assertTrue(src.startswith('./assets/'))
                svg = ElementTree.parse(ROOT / src).getroot()
                self.assertEqual(svg.tag, '{http://www.w3.org/2000/svg}svg')
                ids = {e.get('id') for e in svg.iter() if e.get('id')}
                for element in svg.iter():
                    self.assertNotIn(element.tag.split('}')[-1], ['style', 'script', 'foreignObject'])
                    for attr, value in element.attrib.items():
                        if attr.endswith('href'):
                            self.assertTrue(value.startswith('#') and value[1:] in ids)
                        for ref in re.findall(r'url\((.*?)\)', value):
                            self.assertTrue(ref.startswith('#') and ref[1:] in ids)


if __name__ == '__main__':
    unittest.main()
