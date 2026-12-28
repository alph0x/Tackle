# shiftlog 0.3

```sh
python3 -m shiftlog add 2026-12-05T09:00 2026-12-05T13:00 "Ana"
python3 -m shiftlog export
```

`export` writes one JSON object per line, oldest shift first. Times are local, without a zone.
The file of shifts is `shifts.jsonl`, or the path in `SHIFTLOG_FILE`.
