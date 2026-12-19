'''Edge case tests for query behaviour.'''

import tempfile
import unittest
from pathlib import Path

from src.ragidx import build_index, query_index


class EmptyQueryTests(unittest.TestCase):
    def test_empty_query_returns_no_results(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            notes = root / 'notes'
            notes.mkdir()
            (notes / 'note.md').write_text(
                '# Note\n\nSQLite keyword index.\n',
                encoding='utf-8',
            )
            db = root / 'idx.db'
            build_index(notes, db)
            self.assertEqual(query_index(db, '   ', 5), [])


if __name__ == '__main__':
    unittest.main()
