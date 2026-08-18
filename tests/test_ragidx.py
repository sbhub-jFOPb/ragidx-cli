'''Tests for the keyword index.'''

import json
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

from src.ragidx import build_index, main, query_index, stats_index, title_for, tokenize


class TokenizeTests(unittest.TestCase):
    def test_filters_stopwords_and_lowercases(self):
        self.assertEqual(tokenize('The SQLite INDEX is local'), ['sqlite', 'index', 'local'])

    def test_keeps_hyphenated_terms(self):
        self.assertIn('git-hooks', tokenize('Git-hooks and pre-commit checks'))

    def test_title_uses_first_non_empty_line(self):
        path = Path('note.md')
        self.assertEqual(title_for(path, '\n# Heading\nbody'), 'Heading')


class IndexTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.notes = self.root / 'notes'
        self.notes.mkdir()
        (self.notes / 'alpha.md').write_text(
            '# Alpha\n\nSQLite keyword index for local notes.\n',
            encoding='utf-8',
        )
        (self.notes / 'beta.md').write_text(
            '# Beta\n\nGit hooks can rebuild the index before commits.\n',
            encoding='utf-8',
        )
        self.db = self.root / 'idx.db'

    def tearDown(self):
        self.tmp.cleanup()

    def test_build_counts_notes(self):
        self.assertEqual(build_index(self.notes, self.db), 2)

    def test_query_ranks_matching_note(self):
        build_index(self.notes, self.db)
        results = query_index(self.db, 'sqlite keyword', 3)
        self.assertTrue(results)
        self.assertEqual(results[0]['path'], 'alpha.md')
        self.assertGreater(results[0]['score'], 0)

    def test_query_returns_empty_for_unknown_term(self):
        build_index(self.notes, self.db)
        self.assertEqual(query_index(self.db, 'nonexistent', 3), [])

    def test_stats_reports_counts(self):
        build_index(self.notes, self.db)
        data = stats_index(self.db)
        self.assertEqual(data['documents'], 2)
        self.assertGreater(data['unique_terms'], 0)

    def test_missing_directory_raises(self):
        with self.assertRaises(ValueError):
            build_index(self.root / 'missing', self.db)


class CliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.notes = self.root / 'notes'
        self.notes.mkdir()
        (self.notes / 'note.md').write_text(
            '# Note\n\nragidx query test\n',
            encoding='utf-8',
        )
        self.db = self.root / 'idx.db'

    def tearDown(self):
        self.tmp.cleanup()

    def test_build_and_json_query(self):
        output = StringIO()
        with redirect_stdout(output):
            code = main(['build', str(self.notes), '--db', str(self.db)])
        self.assertEqual(code, 0)
        output = StringIO()
        with redirect_stdout(output):
            code = main(['query', 'ragidx', '--db', str(self.db), '--json'])
        self.assertEqual(code, 0)
        payload = json.loads(output.getvalue())
        self.assertEqual(payload[0]['path'], 'note.md')

    def test_build_missing_directory_returns_two(self):
        output = StringIO()
        with redirect_stdout(output):
            code = main(['build', str(self.root / 'missing'), '--db', str(self.db)])
        self.assertEqual(code, 2)
        self.assertIn('error:', output.getvalue())


if __name__ == '__main__':
    unittest.main()
