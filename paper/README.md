# Which Answers Survive a Memory Withdrawal?

[Read the paper](paper.pdf) · [Download the LaTeX source](arxiv-source.zip) · [Inspect the numerical record](../evidence/README.md)

An answer can survive even when the record of a learning process no longer determines a unique policy. This study tests when the answer is identified, what one must ask to resolve a disagreement and how much repair costs. It reports errors against the task as well as discrepancies from complete retraining. The [pilot article](../pilot/README.md) has separate tasks, training code and results.

The paper is an unbranded review copy. It discloses substantial use of generative AI. Its byline and PDF author metadata are blank pending confirmation by the responsible human authors. For submission, set `AuthorLine` in `main.tex` and supply matching contributor metadata. Have each author approve the content. No submission is made by the build.

## Build from the submission archive

The ZIP contains `main.tex`, `values.tex` and `references.tex` at its root. The reference list, equations and vector artwork are self-contained. Use pdfLaTeX, Latin Modern and the standard packages named in the preamble. A network connection, external artwork, shell escape and BibTeX are unnecessary.

```sh
unzip arxiv-source.zip -d article
cd article
pdflatex -no-shell-escape -halt-on-error -interaction=nonstopmode main.tex
pdflatex -no-shell-escape -halt-on-error -interaction=nonstopmode main.tex
pdflatex -no-shell-escape -halt-on-error -interaction=nonstopmode main.tex
```

## Rebuild the data tables and inspect pages

From the repository root with the [study dependencies](../docs/run.md), pdfLaTeX and Poppler installed, use a fresh render directory.

```sh
python -m study.report --check
python -m study.retail_report
python -m study.diagnostics
python -m study.gate_report
python -m study.batch_report
python -m study.order_report
python -m study.cubes
python -m study.parity
python -m study.matched
python -m study.tables
python -m research.bundle --source paper --render .local/main-pages
python -m unittest tests.test_manuscript -v
```

The builder packages the three TeX files, reads them back into an empty temporary directory, compiles three passes and renders every page to PNG. The tests compare the archive contents with the working sources, validate citations and measurements, and ingest the resulting PDF as memory. The [reproduction guide](../docs/run.md) links to the separate registered comparisons. A matching build is evidence of source completeness. Scientific and authorship review are separate steps.
