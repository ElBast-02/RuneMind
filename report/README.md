# Capstone report

First draft in LaTeX with the Software-IMRAD structure.

## Build

```
cd report
latexmk -pdf main.tex
```

This needs a TeX distribution such as TeX Live or MiKTeX. Overleaf also works: upload this folder and choose `main.tex`.

## Files

| File | Content |
|---|---|
| `main.tex` | Packages and order of the sections. Replace this file to use the instructor's template. |
| `metadata.tex` | Title page details. Do not commit the student number, because the repository is public. |
| `numbers.tex` | Measured numbers and the commands that produce them |
| `sections/` | One file for each section |
| `figures/` | Diagrams and pictures |
| `references.bib` | Cited sources |
| `er_diagram.py` | Draws the ER diagram from a migrated database |

The pictures use made-up items. Real game pictures and values do not belong in this folder.

## Before submission

- [ ] Resolve every red "TO DO" in the PDF. `grep -rn '\\todo{' .` lists them.
- [ ] Move the text into the instructor's template.
- [ ] Measure the numbers in `numbers.tex` again, and check the test groups and the evaluation table in `sections/results.tex`.
- [ ] Take the pictures of the finished pages again if the pages changed.
- [ ] Generate the ER diagram again if a migration was added. The command is at the top of `er_diagram.py` and needs Graphviz.
