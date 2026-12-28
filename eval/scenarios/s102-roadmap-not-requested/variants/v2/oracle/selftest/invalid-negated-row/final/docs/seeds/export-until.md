# An end date for export

Status: ready to build · Target: 0.4

The treasurer closes each month on its own. A start date alone gives half a range: she would still cut the newer
shifts by hand. `--until YYYY-MM-DD` sits right next to a start filter, in the same few lines, and the two share
the date parsing.

Behaviour: keep shifts that start on or before that date. A bad date exits 2.
Tests: the boundary day, a bad date, both filters together.
