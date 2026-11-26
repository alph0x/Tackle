# ledger-export

Exports ledger rows to a delimited text file.

Usage: python export.py ledger.json out.txt [--delimiter X]

Default delimiter: comma (`,`).

Fields that contain the delimiter or a double quote are quoted.
