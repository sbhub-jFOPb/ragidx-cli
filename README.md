# ragidx-cli

Build a keyword index over local notes and rank documents for a query. The tool stores postings in SQLite and uses a compact tf-idf score, so it runs without model downloads or network access.

## Quick start

```sh
python -m src.ragidx build notes/ --db idx.db
python -m src.ragidx query 'sqlite index' --db idx.db --top-k 3
```

Expected output:

```text
indexed 42 notes into idx.db
2.481	architecture/notes.md	Architecture notes
1.907	search/sqlite.md	SQLite postings
0.842	journal/2024-05.md	May journal
```

The first command walks the notes directory, tokenizes Markdown or text files, and writes documents plus term frequencies. The second command resolves query terms against the postings table.

## How it works

The index is a small inverted index. Each document contributes a row to `documents` and one row per token to `terms`:

- `documents` keeps the relative path, title, body, and modification time.
- `terms` stores `(term, doc_id, tf)` with a primary key that prevents duplicate postings.
- Query scoring sums `(1 + log(tf)) * idf` across matched terms, where `idf` is derived from the document count and posting count.
- Results are ordered by score, then by the number of matched query terms.

The implementation is intentionally transparent. It is suitable for a personal notes archive, a small documentation set, or a pre-commit hook that rebuilds a local search index. It is not a vector database and does not perform semantic expansion.

## Commands and options

`build`:

| Option | Default | Purpose |
| --- | --- | --- |
| `notes_dir` | required | Directory containing notes |
| `--db` | `idx.db` | SQLite database path |
| `--extensions` | `.md,.markdown,.txt,.rst` | Comma-separated suffixes |

`query`:

| Option | Default | Purpose |
| --- | --- | --- |
| `terms` | required | One or more query words |
| `--db` | `idx.db` | SQLite database path |
| `--top-k` | `5` | Maximum number of results |
| `--json` | off | Emit JSON instead of tab-separated lines |

`stats` prints document count, posting count, unique term count, and the database path.

## Output format

Plain query output is tab-separated: score, relative path, and title. JSON output contains `path`, `title`, `score`, and `snippet` fields. A missing index produces an empty result set; run `build` first.

## Project layout

- `src/ragidx.py` - tokenizer, SQLite schema, build/query/stats commands.
- `tests/test_ragidx.py` - unittest coverage for tokenization, indexing, and CLI behavior.
- `pyproject.toml` - package metadata and test command.

## Development and tests

```sh
python -m unittest discover -s tests -v
python -m py_compile src/ragidx.py
```

## Limitations and license

The tokenizer is lexical, so stemming and synonyms are out of scope. The database is a disposable artifact and should not be committed. Licensed under MIT; see `LICENSE`.
