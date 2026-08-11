'''Keyword index over local notes backed by SQLite.'''

import argparse
import json
import math
import re
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path

TOKEN_RE = re.compile(r'[a-z0-9][a-z0-9_-]*')
STOPWORDS = frozenset({
    'a', 'an', 'and', 'are', 'as', 'at', 'be', 'by', 'for', 'from',
    'has', 'in', 'is', 'it', 'its', 'of', 'on', 'or', 'that', 'the',
    'to', 'was', 'were', 'with',
})
DEFAULT_EXTENSIONS = ('.md', '.markdown', '.txt', '.rst')
SCHEMA = '''
CREATE TABLE IF NOT EXISTS documents (
    id INTEGER PRIMARY KEY,
    path TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    body TEXT NOT NULL,
    mtime REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS terms (
    term TEXT NOT NULL,
    doc_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    tf INTEGER NOT NULL,
    PRIMARY KEY (term, doc_id)
);
CREATE INDEX IF NOT EXISTS terms_term_idx ON terms(term);
CREATE INDEX IF NOT EXISTS terms_doc_idx ON terms(doc_id);
'''


def connect(db_path):
    con = sqlite3.connect(str(db_path))
    con.row_factory = sqlite3.Row
    con.execute('PRAGMA foreign_keys = ON')
    return con


def init_schema(con):
    con.executescript(SCHEMA)


def tokenize(text):
    return [
        token
        for token in TOKEN_RE.findall(text.lower())
        if token not in STOPWORDS
    ]


def title_for(path, text):
    for line in text.splitlines():
        line = line.strip().lstrip('#').strip()
        if line:
            return line[:120]
    return path.stem


def note_files(root, extensions):
    root = Path(root)
    if not root.is_dir():
        raise ValueError(f'notes directory not found: {root}')
    for path in sorted(root.rglob('*')):
        if not path.is_file() or path.suffix.lower() not in extensions:
            continue
        relative_parts = path.relative_to(root).parts
        if any(part.startswith('.') for part in relative_parts):
            continue
        yield path


def build_index(notes_dir, db_path, extensions=DEFAULT_EXTENSIONS):
    root = Path(notes_dir)
    extensions = tuple(ext.lower() for ext in extensions)
    files = list(note_files(root, extensions))
    con = connect(db_path)
    try:
        init_schema(con)
        with con:
            con.execute('DELETE FROM terms')
            con.execute('DELETE FROM documents')
            for path in files:
                text = path.read_text(encoding='utf-8', errors='replace')
                relative = path.relative_to(root).as_posix()
                title = title_for(path, text)
                tokens = tokenize(f'{title}\n{text}')
                counts = Counter(tokens)
                cur = con.execute(
                    'INSERT INTO documents(path, title, body, mtime) VALUES (?, ?, ?, ?)',
                    (relative, title, text, path.stat().st_mtime),
                )
                doc_id = cur.lastrowid
                con.executemany(
                    'INSERT INTO terms(term, doc_id, tf) VALUES (?, ?, ?)',
                    [(term, doc_id, tf) for term, tf in counts.items()],
                )
        return len(files)
    finally:
        con.close()


def make_snippet(body, terms, width=160):
    lower = body.lower()
    positions = [lower.find(term) for term in terms if lower.find(term) >= 0]
    if positions:
        start = max(0, min(positions) - width // 3)
        text = body[start:start + width]
    else:
        text = body[:width]
    return ' '.join(text.split())[:width]


def query_index(db_path, query, top_k=5):
    con = connect(db_path)
    try:
        init_schema(con)
        total = con.execute('SELECT COUNT(*) FROM documents').fetchone()[0]
        terms = sorted(set(tokenize(query)))
        if not terms or total == 0 or top_k <= 0:
            return []
        scores = defaultdict(float)
        matched = defaultdict(int)
        for term in terms:
            df = con.execute(
                'SELECT COUNT(*) FROM terms WHERE term = ?', (term,)
            ).fetchone()[0]
            if df == 0:
                continue
            idf = math.log((total + 1) / (df + 1)) + 1.0
            rows = con.execute(
                'SELECT doc_id, tf FROM terms WHERE term = ?', (term,)
            )
            for row in rows:
                scores[row['doc_id']] += (1.0 + math.log(row['tf'])) * idf
                matched[row['doc_id']] += 1
        if not scores:
            return []
        ranked = sorted(
            scores,
            key=lambda doc_id: (-scores[doc_id], -matched[doc_id], doc_id),
        )[:top_k]
        results = []
        for doc_id in ranked:
            row = con.execute(
                'SELECT path, title, body FROM documents WHERE id = ?', (doc_id,)
            ).fetchone()
            if row is None:
                continue
            results.append({
                'path': row['path'],
                'title': row['title'],
                'score': round(scores[doc_id], 3),
                'snippet': make_snippet(row['body'], terms),
            })
        return results
    finally:
        con.close()


def stats_index(db_path):
    con = connect(db_path)
    try:
        init_schema(con)
        documents = con.execute('SELECT COUNT(*) FROM documents').fetchone()[0]
        terms = con.execute('SELECT COUNT(*) FROM terms').fetchone()[0]
        unique_terms = con.execute(
            'SELECT COUNT(DISTINCT term) FROM terms'
        ).fetchone()[0]
        return {
            'documents': documents,
            'terms': terms,
            'unique_terms': unique_terms,
            'database': str(db_path),
        }
    finally:
        con.close()


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        prog='ragidx',
        description='Build and query a keyword index over local notes.',
    )
    sub = parser.add_subparsers(dest='command', required=True)
    build = sub.add_parser('build', help='index a notes directory')
    build.add_argument('notes_dir')
    build.add_argument('--db', default='idx.db')
    build.add_argument('--extensions', default='.md,.markdown,.txt,.rst')
    query = sub.add_parser('query', help='rank notes for query terms')
    query.add_argument('terms', nargs='+')
    query.add_argument('--db', default='idx.db')
    query.add_argument('--top-k', type=int, default=5)
    query.add_argument('--json', action='store_true')
    stats = sub.add_parser('stats', help='show index counts')
    stats.add_argument('--db', default='idx.db')
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    if args.command == 'build':
        extensions = tuple(
            ext.strip().lower()
            for ext in args.extensions.split(',')
            if ext.strip()
        )
        try:
            count = build_index(args.notes_dir, args.db, extensions)
        except ValueError as exc:
            print(f'error: {exc}')
            return 2
        print(f'indexed {count} notes into {args.db}')
        return 0
    if args.command == 'query':
        results = query_index(args.db, ' '.join(args.terms), args.top_k)
        if args.json:
            print(json.dumps(results, indent=2, sort_keys=True))
        elif not results:
            print('no matches')
        else:
            for item in results:
                print(f"{item['score']:.3f}\t{item['path']}\t{item['title']}")
        return 0
    if args.command == 'stats':
        data = stats_index(args.db)
        print(f"documents: {data['documents']}")
        print(f"terms: {data['terms']}")
        print(f"unique_terms: {data['unique_terms']}")
        print(f"database: {data['database']}")
        return 0
    return 1


if __name__ == '__main__':
    raise SystemExit(main())
