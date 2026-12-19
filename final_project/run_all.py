"""Run the household model and produce the tables and figures."""

import argparse
import time
from pathlib import Path

import numpy as np
from threadpoolctl import threadpool_limits

from src.main import run_experiments
from src.model import EconomicParameters, NumericalParameters
from src.reporting import compile_pdf


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--quick", action="store_true", help="Solve the first grid only.")
    mode.add_argument("--pdf", action="store_true", help="Compile the paper after the full run.")
    args = parser.parse_args()

    np.random.seed(2026)
    par = EconomicParameters()
    mpar = NumericalParameters()
    root = Path(__file__).resolve().parent

    start = time.perf_counter()
    with threadpool_limits(limits=1):
        run_experiments(par, mpar, root / "output", args.quick)
    if args.pdf:
        compile_pdf(root / "writeup")
    print(f"Time elapsed = {time.perf_counter() - start:.1f} seconds")
