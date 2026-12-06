"""The guide of the repository (docs/guide), as tools/build_guide_site.py makes it: that it builds and every link holds, that it has the
pages a player needs, that nothing in it points anywhere but to the site and to the project, and that its pictures are what their
record says: made with a simulated pedal, light, each with its words. Offline; no browser, and nothing here is a test of a pedal."""
from __future__ import annotations

import hashlib
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'tools'), str(ROOT / 'tests')]
import build_guide_site as guide  # noqa: E402
from test_guide_site import Tags  # noqa: E402

GUIDE = ROOT / 'docs/guide'


class TheGuideOfTheRepository(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files, cls.report = guide.render(GUIDE)
        cls.pages = {name: data.decode('utf-8') for name, data in cls.files.items() if name.endswith('.html')}
        cls.nav = json.loads((GUIDE / 'nav.json').read_text(encoding='utf-8'))

    def test_it_builds_and_every_link_holds(self):
        self.assertEqual(guide.check(self.files), [])
        self.assertEqual(self.report['pages'], len(self.pages))

    def test_it_has_what_a_player_needs(self):
        for page in ('index', 'first-run', 'chains', 'scenes', 'footswitches', 'midi', 'midi-reference', 'stage-view', 'guitar-profiles', 'captures-and-irs',
                     'usb-audio', 'bluetooth-editor', 'bluetooth-midi', 'bluetooth-audio', 'processor-speed', 'troubleshooting', 'limits', 'recovery', 'platforms'):
            self.assertIn(page + '.html', self.pages)
        first = self.pages['first-run.html']
        first = first[first.index('<article>'):]
        order = [first.index(words) for words in ('Extract all', 'straight to the computer', 'saves the whole pedal', 'writes HyperRig', 'adds three to start with',
                                                  'New blank preset', 'Save to…', 'Saved in')]
        self.assertEqual(order, sorted(order))                                           # from the copy and the installation to the saved preset

    def test_nothing_points_outside_but_to_the_project(self):
        seen = set()
        for name, data in self.files.items():
            if name.endswith(('.html', '.css', '.js', '.json')):
                seen |= set(guide.URL.findall(data.decode('utf-8')))
        self.assertTrue(seen)
        self.assertEqual(sorted(u for u in seen if not guide.allowed(u.rstrip('.,;'))), [])
        for name, text in self.pages.items():
            page = Tags(text)
            self.assertEqual([a.get('src') for a in page.all('script')], [guide.relative('assets/site.js', name)], name)
            self.assertEqual([a.get('href') for a in page.all('link')], [guide.relative('assets/site.css', name)], name)
            self.assertEqual([t for t, _ in page.tags if t in ('iframe', 'video', 'audio', 'embed', 'object', 'style')], [], name)
            self.assertFalse([a for _, a in page.tags if any(k.startswith('on') for k in a)], name)             # no script in the pages themselves

    def test_every_page_can_be_read_and_reached(self):
        names = [p if isinstance(p, str) else p['page'] for s in self.nav['sections'] for p in s['pages']]
        self.assertEqual(sorted(n + '.html' for n in names), sorted(self.pages))
        for name, text in self.pages.items():
            page = Tags(text)
            self.assertEqual(page.all('html')[0].get('lang'), 'en', name)
            self.assertEqual(len(page.all('h1')), 1, name)
            self.assertEqual(len(page.all('main', id='content')), 1, name)
            self.assertEqual(page.all('a', class_='skip')[0]['href'], '#content', name)
            self.assertTrue(page.all('meta', name='viewport'), name)
            self.assertTrue(page.all('meta', name='description')[0]['content'], name)
            self.assertTrue(page.text('title')[0], name)
            self.assertEqual(len([a for a in page.all('a') if a.get('aria-current') == 'page']), 1, name)
            self.assertTrue(all(a.get('alt', '').strip() for a in page.all('img')), name)
            self.assertTrue(page.all('label', for_='search-field'), name)
            reachable = {a['href'].split('#')[0] for a in page.all('a') if a.get('href', '').endswith('.html')}
            self.assertTrue(set(self.pages) <= reachable, name)                           # the navigation leads everywhere from everywhere

    def test_the_pictures_are_what_their_record_says(self):
        record = json.loads((GUIDE / 'images/pictures.json').read_text(encoding='utf-8'))
        self.assertEqual((record['device_io'], record['hardware_test'], record['made_from']['pedal']), (False, False, 'simulated'))
        there = {p.name: p for p in (GUIDE / 'images').iterdir() if p.suffix != '.json'}
        self.assertEqual(sorted(record['files']), sorted(there))
        for name, path in there.items():
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), record['files'][name]['sha256'], name)
        self.assertEqual(self.report['pictures'] + 2 * self.report['animations'], len(there))

    def test_an_animation_is_light_and_has_its_still_picture_and_its_words(self):
        moving = sorted(p for p in (GUIDE / 'images').glob('*.gif'))
        self.assertTrue(moving)
        for path in moving:
            self.assertLessEqual(path.stat().st_size, 300_000, path.name)
            self.assertEqual(tuple(guide.picture_size(path.read_bytes(), path.name)), tuple(guide.picture_size(path.with_suffix('.png').read_bytes(), path.name)))
        for name, text in self.pages.items():
            page = Tags(text)
            for frame in page.all('a', class_='anim-frame'):
                self.assertTrue(frame['href'].endswith('.gif') and frame['data-still'].endswith('.png'), name)
            stills = [a['src'] for a in page.all('img')]
            self.assertFalse([s for s in stills if s.endswith('.gif')], name)             # nothing moves before it is asked for
        self.assertLess(sum(len(d) for d in self.files.values()), 4_000_000)

    def test_every_picture_says_that_the_pedal_is_simulated(self):
        for name, text in self.pages.items():
            page = Tags(text)
            figures = len([a for a in page.all('figure') if a.get('class') != 'to-be-made'])
            captions = page.text('figcaption')
            self.assertEqual(len(captions), figures, name)
            for caption in captions:
                self.assertRegex(caption.lower(), r'simulated', f'{name}: {caption}')

    def test_what_is_still_to_be_made_is_seen_in_the_page(self):
        to_be_made = self.report['to_be_made']
        self.assertEqual(sum(text.count('class="to-be-made"') for text in self.pages.values()), len(to_be_made))
        for entry in to_be_made:
            self.assertIn(entry['kind'], self.pages[entry['page'] + '.html'])


if __name__ == '__main__':
    unittest.main()
