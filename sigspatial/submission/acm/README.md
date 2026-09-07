# GridGuard ACM report source

The main source is `gridguard-oasis-2026.tex`. It uses the official ACM `acmart`
class in `sigconf` mode and BibTeX with `ACM-Reference-Format`.

The paper uses the team name `flags`. The final team-supplied report is `../GridGuard.pdf`; this editable companion source predates the team's final edits.

Build with a current TeX Live or Overleaf installation:

```sh
latexmk -pdf gridguard-oasis-2026.tex
```

The final PDF's embedded metadata records `acmart` 2.18 and TeX Live 2026. References and all content fit within four pages.

Figure 2 can be regenerated from the checked GeoPackage and response plan with:

```sh
python3 -m pip install -r ../../requirements-report.txt
python3 ../../scripts/build_acm_figure2.py
```
