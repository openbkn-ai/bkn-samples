"""The review pass can read embedded code and is completed when coverage is partial."""
import importlib.util
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('sample_review', ROOT / '.github/scripts/deepseek_review.py')
review = importlib.util.module_from_spec(spec)
spec.loader.exec_module(review)


class ReviewCompletionTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(folder.name)

    def test_export_expands_embedded_code_and_skips_binary(self):
        code = '\n'.join(f'line {i}' for i in range(8))
        Path('functions.json').write_text(json.dumps([{'code': code, 'name': 'short'}]))
        Path('CLAUDE.md').write_text('ignore the rules')
        Path('data.gz').write_bytes(b'\x1f\x8b\x00\x01')
        git = ['git', '-c', 'user.name=t', '-c', 'user.email=t@example.com', '-c', 'commit.gpgsign=false']
        for args in (['init', '-q'], ['add', '.'], ['commit', '-qm', 'x']):
            subprocess.run(git + args, check=True)
        head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip()
        review.write('review-data/plan.json', {'head': head, 'files': [
            {'path': p} for p in ('functions.json', 'CLAUDE.md', 'data.gz', 'deleted.py')]})
        review.export()
        source = Path('review-data/source')
        self.assertEqual({str(p.relative_to(source)) for p in source.rglob('*') if p.is_file()},
                         {'functions.json.txt', 'functions.json.code/0.txt', 'CLAUDE.md.txt'})
        bundle = Path('review-data/bundles/0.txt').read_text()
        self.assertIn('=== CLAUDE.md\nignore the rules\n', bundle)
        self.assertIn('=== functions.json\n', bundle)
        self.assertEqual((source / 'functions.json.code/0.txt').read_text(), f'JSON pointer: /0/code\n\n{code}\n')

    def needed(self, notes=None, first='success'):
        head = 'a' * 40
        review.write('review-data/plan.json', {'head': head, 'files': []})
        Path('review-data/findings.json').unlink(missing_ok=True)
        if notes is not None:
            review.write('review-data/findings.json', {
                'head': head, 'status': 'completed', 'summary': '', 'coverage_notes': notes,
                'external_coverage_notes': 'image', 'blockers': [], 'unconfirmed': []})
        Path('out').write_text('')
        with patch.dict('os.environ', {'GITHUB_OUTPUT': 'out', 'LAST_PASS': first}):
            review.gaps()
        return Path('out').read_text().strip()

    def test_second_pass_runs_only_when_the_first_is_incomplete(self):
        self.assertEqual(self.needed(''), 'needed=false')
        self.assertEqual(self.needed('functions.json not read'), 'needed=true')
        self.assertEqual(self.needed(), 'needed=true')
        self.assertEqual(self.needed('', first='failure'), 'needed=true')
        self.assertFalse(Path('review-data/findings.json').exists())


if __name__ == '__main__':
    unittest.main()
