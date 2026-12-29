# pantry

Keep track of what is in the cupboard, from the command line.

```sh
python3 -m pantry add rice 2
python3 -m pantry take rice 1
python3 -m pantry list
```

The stock is kept in `pantry.json`; pass `--file` before the command to use another file.

Run the tests with `python3 -m unittest`.
