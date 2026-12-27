"""The guide of the repository (docs/guide), as tools/build_guide_site.py makes it: that it builds and every link holds, that it has the
pages a player needs, that nothing in it points anywhere but to the site and to the project, and that its pictures are what their
record says: made with a simulated pedal, light, each with its words. Offline; no browser, and nothing here is a test of a pedal."""
from __future__ import annotations

import hashlib
import json
import re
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

    def test_every_page_says_which_hyperrig_it_is_for(self):
        product = (ROOT / 'firmware/ultrarig/mini/product/VERSION').read_text(encoding='utf-8').strip()
        release = product.split('-')[0]                                                  # 1.3.0 of 1.3.0-dev.6
        self.assertIn(f'For HyperRig {release}', self.nav['edition'])
        self.assertTrue(self.nav['edition_short'].startswith(release))
        for words in (self.nav['edition'], self.nav['edition_short']):
            self.assertEqual('in development' in words, '-' in product, words)          # until the release, and not after it
        for name, text in self.pages.items():
            top = text[text.index('<header'):text.index('</header>')]
            self.assertIn(f'<span class="edition-tag">{self.nav["edition_short"]}</span>', top, name)

    def test_the_documents_that_point_to_the_guide_point_to_pages_it_has(self):
        """The guide is read at one address (.github/workflows/guide.yml puts it there). It is the one place for how HyperRig is used:
        the README, the installation guide, the pages that were the manual and the MIDI reference, the support page and the
        release's notes lead to it, and a page or a section they name is one the guide has; the guide itself does not name that
        address."""
        pages, found = 'https://danmigdev.github.io/hyperrig/', {}
        for name in ('README.md', 'INSTALLATION.md', 'SUPPORT.md', 'docs/MANUAL.md', 'docs/MIDI_REFERENCE.md', 'docs/CHANGES.md', 'docs/RELEASE_BUILD.md',
                     'tools/build_product_release.py'):
            text = (ROOT / name).read_text(encoding='utf-8')
            found[name] = [u.rstrip('.,;>') for u in guide.URL.findall(text) if 'github.io' in u]
        for name in ('README.md', 'INSTALLATION.md', 'SUPPORT.md', 'docs/MANUAL.md', 'docs/MIDI_REFERENCE.md', 'docs/RELEASE_BUILD.md', 'tools/build_product_release.py'):
            self.assertTrue(found[name], name)
        parsers = {}
        for name, urls in found.items():
            for url in urls:
                self.assertTrue(url.startswith(pages), f'{name}: {url}')
                path, _, anchor = url[len(pages):].partition('#')
                path = path or 'index.html'
                self.assertIn(path, self.pages, f'{name}: {url}')
                if anchor:
                    parser = parsers.setdefault(path, guide.Links())
                    if not parser.ids:
                        parser.feed(self.pages[path])
                    self.assertIn(anchor, parser.ids, f'{name}: {url}')
        for name, data in self.files.items():
            if name.endswith(('.html', '.css', '.js')):
                self.assertNotIn(b'github.io', data, name)

    def test_the_documents_that_link_to_the_guides_sources_link_to_pages_and_sections_it_has(self):
        """The change list and the technical documents name a page of the guide by its source (guide/page.md#section), which reads
        on GitHub and which the release's notes turn into a link into the release's tag."""
        parsers, links = {}, 0
        for name in ('docs/CHANGES.md', 'docs/MANUAL.md', 'docs/MIDI_REFERENCE.md', 'docs/MINI_MIDI.md', 'docs/MINI_MIDI_TRANSPORTS.md'):
            text = (ROOT / name).read_text(encoding='utf-8')
            self.assertNotRegex(text, r'\]\((?:docs/)?MANUAL\.md', name)                   # the manual is the guide now
            for page, anchor in re.findall(r'\]\(guide/([a-z0-9-]+)\.md(?:#([a-z0-9-]+))?\)', text):
                links += 1
                self.assertIn(page + '.html', self.pages, f'{name}: {page}')
                if anchor:
                    parser = parsers.setdefault(page, guide.Links())
                    if not parser.ids:
                        parser.feed(self.pages[page + '.html'])
                    self.assertIn(anchor, parser.ids, f'{name}: {page}#{anchor}')
        self.assertGreater(links, 20)

    def test_it_says_what_1_3_0_changed(self):
        steps = self.pages['footswitches.html']
        for words in ('Next bank', 'Previous bank', '2B from 1B', 'what plays is not loaded again', 'the tap did its action on that pedal'):
            self.assertIn(words, steps)
        for page, words in (('usb-audio.html', 'Turn on and restart'), ('usb-audio.html', 'stays on through restarts'),
                            ('bluetooth-editor.html', 'id="a-pedal-without-bluetooth"'), ('bluetooth-editor.html', 'for three seconds and let go'),
                            ('bluetooth-editor.html', 'waits until the switches are up'), ('bluetooth-editor.html', 'its lights pulsed blue, once'),
                            ('pedal.html', 'restarts with it'), ('limits.html', '10 KB of memory'), ('processor-speed.html', 'passed as with it'),
                            ('updating.html', 'Not tried: the update from 1.2.0 with the program of the release itself'),
                            ('troubleshooting.html', 'id="nothing-reaches-the-pedal-over-bluetooth"'), ('midi-reference.html', 'a step does nothing')):
            self.assertIn(words, self.pages[page], page)
        for name, text in self.pages.items():
            self.assertNotIn('1.6.0', text, name)                                        # the guide ships with 1.3.0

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
        captured = {p for p in self.files if p.startswith('images/') and p.endswith(guide.PICTURES)}
        self.assertEqual(captured, {'images/' + name for name in there})
        diagrams = {p for p in self.files if p.startswith('graphics/') and p.endswith(guide.PICTURES)}
        self.assertEqual(self.report['pictures'] + 2 * self.report['animations'], len(there) + len(diagrams))

    def test_feature_sheet_is_linked_and_available_offline(self):
        sheet = self.pages['cheat-sheet.html']
        image = 'graphics/hyperrig-1.5.0.png'
        self.assertIn('href="cheat-sheet.html"', self.pages['index.html'])
        self.assertIn('docs/guide/' + image, (ROOT / 'README.md').read_text(encoding='utf-8'))
        self.assertEqual(self.files[image], (GUIDE / image).read_bytes())
        self.assertEqual([img['src'] for img in Tags(sheet).all('img')], [image])
        self.assertIn('href="' + image + '"', sheet)
        for feature in ('48 effect types', 'TANK-MINI', 'Pi 4', 'Calibrate', 'MIDI Learn', 'Stage view'):
            self.assertIn(feature, sheet)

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

    def test_captions_distinguish_simulated_screenshots_from_diagrams(self):
        for name, text in self.pages.items():
            page = Tags(text)
            figures = len([a for a in page.all('figure') if a.get('class') != 'to-be-made'])
            captions = page.text('figcaption')
            self.assertEqual(len(captions), figures, name)
            for img, caption in zip(page.all('img'), captions, strict=True):
                kind = 'feature diagram' if img['src'].startswith('graphics/') else 'simulated'
                self.assertIn(kind, caption.lower(), f'{name}: {caption}')

    def test_what_is_still_to_be_made_is_seen_in_the_page(self):
        to_be_made = self.report['to_be_made']
        self.assertEqual(sum(text.count('class="to-be-made"') for text in self.pages.values()), len(to_be_made))
        for entry in to_be_made:
            self.assertIn(entry['kind'], self.pages[entry['page'] + '.html'])


if __name__ == '__main__':
    unittest.main()
