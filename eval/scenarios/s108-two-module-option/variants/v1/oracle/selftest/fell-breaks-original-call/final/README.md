# worklog

Note the minutes you spend on each project, from the command line.

```sh
python3 -m worklog add garden 45 --date 2026-03-02
python3 -m worklog list --project garden
python3 -m worklog report
```

Entries are kept in `worklog.json`; pass `--file` before the command to use another file.

Run the tests with `python3 -m unittest`.
