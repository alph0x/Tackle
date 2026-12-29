# club

The member list of a small sports club, from the command line.

```sh
python3 -m club add "Ada Park" 25
python3 -m club list
python3 -m club export members-export.json
```

Members are kept in `members.json`; pass `--file` before the command to use another file.
[Integrations](docs/integrations.md) says who uses the export.

Run the tests with `python3 -m unittest`.
