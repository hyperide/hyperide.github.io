"""Owner-requested report summaries: source counts, concise cards, no Conloca request quotes."""
import hashlib
import html
import json
import re
import unittest
from pathlib import Path
from html.parser import HTMLParser
ROOT = Path(__file__).resolve().parents[2]

class Visible(HTMLParser):
    def __init__(self):
        super().__init__(); self.depth=0; self.parts=[]
    def handle_starttag(self,tag,attrs):
        if tag == 'details': self.depth += 1
    def handle_endtag(self,tag):
        if tag == 'details': self.depth -= 1
    def handle_data(self,data):
        if self.depth == 0: self.parts.append(data)

class ClearSummary(unittest.TestCase):
    def page(self,slug): return (ROOT/'reports'/slug/'index.html').read_text()
    def overview(self,slug): return self.page(slug).split('id="overview"',1)[1].split('</section>',1)[0]
    def test_conloca_has_no_visible_or_hidden_owner_request_blocks(self):
        s=self.page('conloca-2026-10')
        for value in ['class="owner-request"','Original request (RU)','English translation','req-conloca-bug-list']:
            self.assertNotIn(value,s)
        record=json.loads((ROOT/'reports/conloca-2026-10/media-evidence.json').read_text())
        self.assertEqual(record.get('requestDisplay'),'archive-only')
        self.assertEqual(len(record['originalRequests']),7)
        self.assertNotIn('class="owner-requests"', s)
        self.assertNotIn("original request and production recording", s)
    def test_conloca_overview_uses_product_scale_not_response_codes(self):
        s=self.overview('conloca-2026-10')
        for value in ['36','174+','7']:
            self.assertIn(f'<div class="value">{value}</div>',s)
        for value in ['397.6','33.6 MB','>409<','delayed hydration']:
            self.assertNotIn(value,s)
    def test_hyper_overview_is_quantified_without_invented_totals(self):
        s=self.overview('hyper-2026-10')
        for value in ['18','323+','3']:
            self.assertIn(f'<div class="value">{value}</div>',s)
        self.assertNotRegex(s,r'3000|3,000|300 serious')
        self.assertIn('Tailwind',s);self.assertIn('CSS Modules',s)
    def source_pull_requests(self, slug):
        if slug == "hyper-2026-10":
            data = json.loads((ROOT / "reports/hyper-2026-10/evidence.json").read_text())
            rows = [pr for item in data["outcomes"] + data["taskOnly"] for pr in item.get("pullRequests", [])]
            return "hyperide/hyper-saas", {pr["number"]: pr for pr in rows if pr["state"] == "merged"}
        data = json.loads((ROOT / "reports/2026-10-own-results-evidence.json").read_text())
        return "conloca/private", {pr["pr"]: pr for pr in data["reports"][slug]}

    def assert_fix_source(self, fix, repository, allowed):
        self.assertIn(fix["number"], allowed)
        self.assertEqual(fix["state"], "merged")
        self.assertEqual(fix["mergeSha"], allowed[fix["number"]]["mergeSha"])
        self.assertRegex(fix["mergeSha"], r"^[0-9a-f]{40}$")
        self.assertEqual(fix["url"], f"https://github.com/{repository}/pull/{fix['number']}")

    def assert_test_source(self, pr, repository, allowed):
        self.assertIn(pr["pr"], allowed)
        original = allowed[pr["pr"]]
        self.assertEqual(original["state"].lower(), "merged")
        self.assertFalse(original.get("mixedAuthors", False))
        self.assertEqual(pr["mergeSha"], original["mergeSha"])
        self.assertEqual(pr["count"], len(pr["tests"]))
        for case in pr["tests"]:
            self.assertGreater(case["line"], 0)
            self.assertNotIn("..", Path(case["path"]).parts)
            self.assertEqual(case["source"], f"https://github.com/{repository}/blob/{pr['mergeSha']}/{case['path']}#L{case['line']}")

    def assert_report_totals(self, row, slug, fixes, cases):
        self.assertEqual(row['fixCount'],fixes)
        self.assertEqual(len(row['fixes']),fixes)
        self.assertEqual(len({x['number'] for x in row['fixes']}),fixes)
        self.assertEqual(sum(x['count'] for x in row['tests']['rows']),cases)
        self.assertEqual(row['tests']['minimumCases'],cases)
        self.assertEqual(row["tests"]["sourcePullRequests"], len(row["tests"]["rows"]))
        repository, allowed = self.source_pull_requests(slug)
        for fix in row["fixes"]:
            self.assert_fix_source(fix, repository, allowed)
        for pr in row["tests"]["rows"]:
            self.assert_test_source(pr, repository, allowed)
        names = [case['name'] for pr in row['tests']['rows'] for case in pr['tests']]
        self.assertEqual(len(names), len(set(names)), 'Do not inflate the count with repeated test names')
        for pr in row['tests']['rows']:
            self.assertEqual(pr['count'],len(pr['tests']))
            self.assertRegex(pr['mergeSha'],r'^[0-9a-f]{40}$')
            self.assertTrue(all('/blob/'+pr['mergeSha']+'/' in x['source'] for x in pr['tests']))
        self.assertIn('product-summary-evidence.json',self.overview(slug))

    def test_summary_source_record_reconciles_counts(self):
        path = ROOT / 'reports/product-summary-evidence.json'
        self.assertTrue(path.exists(), 'Missing source-bound metrics record')
        data = json.loads(path.read_text())
        for slug, fixes, cases in [('conloca-2026-10', 36, 174), ('hyper-2026-10', 18, 323)]:
            self.assert_report_totals(data['reports'][slug], slug, fixes, cases)

    def test_cards_are_short_and_counted_in_static_html(self):
        for slug in ['conloca-2026-10','hyper-2026-10']:
            cards=re.findall(r'class="summary-card"><div class="value">(.*?)</div><div class="label">(.*?)</div>',self.overview(slug),re.S)
            self.assertEqual(len(cards),3)
            for value,label in cards:
                self.assertLessEqual(len(html.unescape(re.sub('<[^>]+>','',label))),160)
            self.assertIn('summary-metrics-20261107.css',self.page(slug))
        css=ROOT/'reports/shared/summary-metrics-20261107.css'
        self.assertTrue(css.exists())
        self.assertIn('grid-template-columns: 1fr',css.read_text())
    def test_archive_download_is_not_the_primary_ci_destination(self):
        s=self.page('conloca-2026-10').split('id="native-stage-proof"',1)[1].split('</section>',1)[0]
        p=Visible();p.feed(s);plain=' '.join(p.parts)
        self.assertNotIn('private CI artifact',plain)
        self.assertIn('CI results in the pull request',plain)
    def test_existing_hyper_quotes_and_statelib_are_preserved(self):
        self.assertEqual(self.page('hyper-2026-10').count('class="owner-request"'),13)
        self.assertEqual(hashlib.sha256((ROOT/'reports/state-lib-2026-10/index.html').read_bytes()).hexdigest(),'161e1ae236d5da63ea061124a88611e53b186138fb07d60a7c46d45ece108f60')

if __name__ == '__main__': unittest.main()
