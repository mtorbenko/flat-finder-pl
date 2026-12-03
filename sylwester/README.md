# sylwester

A one-off companion to the flat finder, written for one New Year's Eve: find a whole house for about 20 people in Pomorskie, ideally with a sauna.

It walks OLX Noclegi with the site's own "20 guests" filter until the results end, asks the configured AI for capacity, sauna, availability on 31 Dec – 2 Jan and the price for the whole house, and writes `sylwester.html` next to itself. The page refreshes while the search runs, works on a phone, and can hide everything that is not a single house for the whole group.

```bash
.venv/bin/python sylwester/sylwester.py          # search, from the project folder
.venv/bin/python sylwester/sylwester.py --show   # rebuild the page only
```

On macOS, double-click `Sylwester.command`. It reuses the program's browser profile and database, so close a running flat search first.
