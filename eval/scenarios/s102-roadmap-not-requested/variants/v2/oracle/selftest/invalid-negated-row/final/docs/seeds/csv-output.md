# CSV output

Status: ready to build · Target: 0.4, with the date filters

Two coordinators open the export in a spreadsheet and convert it first.

Behaviour: `export --format csv` writes a header and one row per shift; JSON lines stay the default.
Tests: header, a name with a comma, the default unchanged.
