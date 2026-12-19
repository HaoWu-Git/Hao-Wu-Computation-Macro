# Return Persistence and Illiquid Saving

Hao Wu · Computational Macro (E8069) · University of Mannheim · HWS 2026

[Paper](writeup/project.pdf) · [LaTeX source](writeup/project.tex)

## Question

In the IKC two-account model a household can trade bonds every year, but it has to wait for an opportunity to trade capital. I let the return on capital vary across households. Does it matter for saving whether a high return today predicts another high return next year?

I compare independent and persistent returns at fixed prices, holding the two possible returns and their long-run frequencies fixed. On the main grid, mean capital rises by 21.57% when persistence increases from zero to 0.6. Mean bonds rise by 23.88%, so the share of wealth in capital falls slightly. The size of the increase in capital depends on the upper limit of the grid (Figure 1).

## Running the model

From the repository root, create the environment once and run the script.

```bash
conda env create -f final_project/environment.yml
conda activate compmacro-project
python final_project/run_all.py
```

If the course setup script has already created the environment, use `conda env update -n compmacro-project -f final_project/environment.yml` in place of the first command.

A full run takes about three minutes on one CPU core. It solves three return processes on four grids and writes the results to [output](output). The distribution is computed by iteration, without simulating a panel.

- `python final_project/run_all.py --quick` solves the first grid and plots the policies of adjusters who start with no capital. These files go to `output/quick/`.
- `python final_project/run_all.py --pdf` runs the full experiment and compiles the paper with pdfLaTeX. To rebuild only the PDF, run `pdflatex project.tex` twice in `final_project/writeup/`.

## Code and results

The loop in [src/main.py](src/main.py) compares constant, independent and persistent returns. For a single economy, start with `solve` in [src/model.py](src/model.py). It sets up the grids, solves the household problem by EGM, constructs the asset transition matrix and finds the stationary distribution. In `hh.K[0, m, i, j]`, 0 denotes an adjuster, m indexes the joint shock, and i and j index opening capital and bonds.

[moments.csv](output/moments.csv) contains one row per economy and grid, including the Euler errors. [effects.csv](output/effects.csv) reports the changes in holdings and the decomposition in equation (9). The zero-wealth check is in [benchmark.csv](output/benchmark.csv) and convergence statistics are in [log.txt](output/log.txt).

[src/reporting.py](src/reporting.py) writes the [tables and values used in the text](output/tables) and [Figure 1](output/figures/persistence.pdf). To run the tests after a full run, use the following commands.

```bash
cd final_project
python -m unittest discover -s src -v
```

## AI use

[src/model.py](src/model.py) is mainly written by myself. AI helped refine the model, implement the experiment, and report. I have reviewed and understood every detail. 
