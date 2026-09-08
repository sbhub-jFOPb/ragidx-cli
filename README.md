# ragidx-cli

Keyword index over local notes backed by SQLite.

## Quick start

```sh
python -m src.ragidx build notes/ --db idx.db
python -m src.ragidx query 'sqlite index' --db idx.db --top-k 3
```

The index stores term frequencies in SQLite and ranks documents with a compact tf-idf score. Run `python -m unittest discover -s tests -v` for tests.
