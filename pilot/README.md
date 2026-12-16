# Preserving Evidence Across Learned Memory Revisions

[Read the PDF](paper.pdf) · [Download the LaTeX source](arxiv-source.zip) · [Inspect the measurements](../results/README.md)

This earlier study reports the learned write policy, migration experiment, partial reconstructions and null results. The [main article](../paper/README.md) studies how a withdrawal changes the learner itself. The author line and PDF author metadata are blank for review. Set `AuthorLine` in `main.tex` when a byline is approved. The PDF metadata uses that value. No submission has been made.

The submission ZIP contains only `main.tex`, `values.tex` and `references.tex`. The references are inline. Figures and tables use native LaTeX. The manuscript does not depend on external images, downloaded fonts, a shell escape or BibTeX.

## Compile the supplied source

Extract into a fresh directory with pdfLaTeX and the standard LaTeX packages geometry, Latin Modern, amsmath, amssymb, booktabs, array, graphicx, xcolor and hyperref.

```sh
unzip arxiv-source.zip -d manuscript
cd manuscript
pdflatex -no-shell-escape -interaction=nonstopmode -halt-on-error main.tex
pdflatex -no-shell-escape -interaction=nonstopmode -halt-on-error main.tex
pdflatex -no-shell-escape -interaction=nonstopmode -halt-on-error main.tex
```

The repository build regenerates the measurements first. From the root use `python -m research.paper`, then `python -m research.bundle --source pilot --render .local/pilot-pages`. Poppler renders the pages under `.local/pilot-pages`. Use `--render` with a fresh output directory when the number of pages changes. The [pre-test selection](https://github.com/nazeeh111/MemHelix/commit/21b316b580da7b1e6e534711486c7a717ee81039) and [transport erratum](../docs/transport-erratum.md) document the evaluation boundary.
