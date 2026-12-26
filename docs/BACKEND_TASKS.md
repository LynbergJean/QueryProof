# Backend functions to write

Each function here holds `raise NotImplementedError` until it is written. Its first line already
gives its inputs and its output.

## Looking up tables

In `queryproof/api/repositories/tables.py`. The guide is already loaded in `self.guide`.

**`find(name)`** returns one `Table`, or `None` if the name isn't in `self.guide.tables`.
- `self.guide.model["tables"][name]` is the table's meaning.
- `self.guide.profile[name]["rows"]` is its number of rows.
- `self.guide.profile[name]["columns"]` maps each column's name to a dictionary with its `type`
  and `empty_percent`. Make a `Column` from each.
- `self.guide.model["joins"]` is a list of sentences. Keep the ones that contain the table's name
  followed by a dot.

**`find_all()`** returns every table. It can call `find` for each name.

Check them with:

```sh
uv run pytest tests/api/test_tables.py -rs
```

`-rs` lists the skipped tests and the function each one is waiting for.
