# Capstone report

The report in the thesis template of T.C. Istanbul Arel University. Its chapters follow the Software-IMRAD structure.

## Build

```
cd report
latexmk -pdf thesis.tex
```

This needs a TeX distribution such as TeX Live or MiKTeX. Overleaf also works: upload this folder and choose `thesis.tex`.

## Files

| File | Content |
|---|---|
| `thesis.tex` | Packages and order of the chapters |
| `arel_thesis.sty`, `logo.png` | Files of the template, not changed |
| `metadata.tex` | Title page details |
| `private.tex` | Student number as `\studentid{...}`. Git ignores this file, because the repository is public. |
| `ml-decision.tex` | All text that depends on the machine-learning decision |
| `numbers.tex` | Measured numbers and the commands that produce them |
| `chapters/` | One file for each chapter |
| `figures/` | Diagrams and pictures |
| `references.bib` | Cited sources |
| `er_diagram.py` | Draws the ER diagram from a migrated database |

The pictures use made-up items. Real game pictures and values do not belong in this folder.

## Before submission

- [ ] Resolve every red "TO DO" in the PDF. `grep -rn '\\todo{' .` lists them.
- [ ] Measure the numbers in `numbers.tex` again, and check the test groups and the evaluation table in `chapters/results.tex`.
- [ ] Take the pictures of the finished pages again if the pages changed.
- [ ] Generate the ER diagram again if a migration was added. The command is at the top of `er_diagram.py` and needs Graphviz.
