The accounting team's spreadsheet import expects semicolon-separated files, so the ledger exporter should produce those by default.

Change the default delimiter in `export.py` to a semicolon, and update the README line that states the default so it matches. That is the whole job: the tests already pass an explicit delimiter and nothing else needs to change.
