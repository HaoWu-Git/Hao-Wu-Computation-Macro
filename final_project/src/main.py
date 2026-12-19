"""The three return processes and the numerical checks."""

from dataclasses import replace

import numpy as np
from scipy.interpolate import RegularGridInterpolator

from .model import EconomicParameters, NumericalParameters, aggregate, average, expected, solve
from .reporting import plot_policies, render, write_results


def run_experiments(par, mpar, out, quick):
    # First refine the grid at U = 10,000, then raise U at the same N.
    grids = [
        replace(mpar, na=50, amax=10_000),
        replace(mpar, na=80, amax=10_000),
        replace(mpar, amax=10_000),
        mpar,
    ]
    if quick:
        grids = grids[:1]
        out = out / "quick"

    check = benchmark()
    rows = []
    effects = []
    for grid in grids:
        print(f"\nN = {grid.na}, U = {grid.amax:,}", flush=True)
        cases = solve_cases(par, grid)
        fixed = result_row("constant", cases["constant"])
        iid = result_row("iid", cases["iid"])
        persistent = result_row("persistent", cases["persistent"])

        change = compare(fixed, iid, persistent, par, grid)
        rows.extend([fixed, iid, persistent])
        effects.append(change)
        print(f"Change in mean capital, persistent vs. iid = {change['persistent_vs_iid']:.2%}")

    write_results(out, check, rows, effects)
    if quick:
        plot_policies(out, cases["persistent"])
    else:
        render(out, par, mpar, check, rows, effects)


def solve_cases(par, mpar):
    # The two risky cases have the same unconditional return distribution.
    fixed = replace(par, delta=0.0, rho_r=None)
    iid = replace(par, rho_r=0.0)
    return {
        "constant": solve(fixed, mpar),
        "iid": solve(iid, mpar),
        "persistent": solve(par, mpar),
    }


def result_row(name, sol):
    row = dict(n=sol.mpar.na, cap=sol.mpar.amax, case=name, delta=sol.par.delta, rho_r=sol.par.rho_r)
    row.update(aggregate(sol))
    row.update(checks(sol))
    print(f"{name:12} b = {row['b_bar']:.5f}    k = {row['k_bar']:.5f}    x = {row['x_bar']:.5f}")
    return row


def compare(base, iid, persistent, par, mpar):
    # Subtract equation (9) for iid returns from the same equation for persistent returns.
    H = 1 - (1 - par.lambda_) * (1 + par.r_bar)
    delta_k = persistent["k_bar"] - iid["k_bar"]
    active = par.lambda_ * (persistent["k_adj"] - iid["k_adj"]) / H
    locked = (1 - par.lambda_) * (persistent["cov_rk"] - iid["cov_rk"]) / H
    boundary = -(persistent["loss_k"] - iid["loss_k"]) / H
    if abs(active + locked + boundary - delta_k) > 1e-6:
        raise ArithmeticError("The decomposition does not add up.")
    return dict(
        n=mpar.na,
        cap=mpar.amax,
        risk_vs_constant=iid["k_bar"] / base["k_bar"] - 1,
        persistent_vs_constant=persistent["k_bar"] / base["k_bar"] - 1,
        persistent_vs_iid=persistent["k_bar"] / iid["k_bar"] - 1,
        delta_k_bar=delta_k,
        active=active,
        locked=locked,
        boundary=boundary,
    )


# Accuracy checks
def benchmark():
    # One income state, constant returns, no wealth. It is optimal to consume all earnings.
    par = EconomicParameters(delta=0.0, rho_r=None)
    mpar = NumericalParameters(na=36, amax=10_000, nh=1)
    sol = solve(par, mpar)
    hh, lam = sol.hh, sol.lam
    err = np.max(np.abs(hh.C[:, 0, 0, 0] - par.y_bar))
    err_b = np.max(np.abs(hh.B[:, 0, 0, 0]))
    err_k = np.max(np.abs(hh.K[:, 0, 0, 0]))
    if max(err, err_b, err_k, abs(1 - lam[0, 0, 0])) > 1e-10:
        raise ArithmeticError("Check the zero-wealth solution.")
    return dict(
        consumption=np.sum(lam * average(hh.C, par)),
        x_error=err,
        zero_mass=lam[0, 0, 0],
        beta_R=par.beta * max(1 + par.r_bar, par.R_b),
    )


def euler_errors(sol, branch, asset):
    par, gri, hh = sol.par, sol.gri, sol.hh
    if (branch, asset) not in [(0, "k"), (0, "b"), (1, "b")]:
        raise ValueError("A non-adjuster only chooses bonds.")
    K, B, C = hh.K[branch], hh.B[branch], hh.C[branch]
    if asset == "k":
        G, W = K, hh.Wk
    else:
        G, W = B, hh.Wb
    J = par.beta * expected(W, gri.Pi)

    # Evaluate x J at the actual choices, before the lottery clips them.
    top = gri.a[-1]
    inside = (K >= 0) & (K <= top) & (B >= 0) & (B <= top)
    err = np.zeros_like(C)
    for m in range(len(gri.y)):
        keep = inside[m]
        marginal = RegularGridInterpolator((gri.a, gri.a), J[m])
        residual = C[m][keep] * marginal((K[m][keep], B[m][keep])) - 1
        # At zero holdings, x J <= 1. Count only violations of the inequality.
        interior = G[m][keep] > 1e-10
        err[m][keep] = np.where(interior, np.abs(residual), np.maximum(residual, 0))

    return err[inside], inside


def euler_summary(sol, branch, asset):
    # Weight the errors only on the window where we can evaluate both choices.
    errors, inside = euler_errors(sol, branch, asset)
    w = sol.lam[inside]
    if w.sum() <= 0:
        raise ArithmeticError("No probability mass inside the Euler window.")
    order = np.argsort(errors)
    cdf = np.cumsum(w[order]) / w.sum()
    j = np.searchsorted(cdf, 0.95)
    return dict(
        coverage=w.sum() / sol.lam.sum(),
        mean=np.average(errors, weights=w),
        p95=errors[order[j]],
        max=errors.max(),
    )


def budget_errors(sol):
    # Only an adjuster can pay for current consumption out of the capital account.
    par, gri, hh = sol.par, sol.gri, sol.hh
    payoff = (1 + gri.r[:, None, None]) * gri.a[None, :, None]
    cash = gri.y[:, None, None] + par.R_b * gri.a[None, None, :]
    err_a = hh.C[0] + hh.B[0] + hh.K[0] - cash - payoff
    err_n = hh.C[1] + hh.B[1] - cash

    budget = max(np.max(np.abs(err_a)), np.max(np.abs(err_n)))
    locked = np.max(np.abs(hh.K[1] - payoff))
    return budget, locked


def checks(sol):
    hh, lam = sol.hh, sol.lam
    budget, locked = budget_errors(sol)
    report = dict(
        backward_steps=hh.it,
        forward_steps=sol.it,
        policy_gap=hh.dist,
        distribution_gap=sol.dist,
        mass_error=abs(lam.sum() - 1),
        min_mass=lam.min(),
        min_x=hh.C.min(),
        budget_error=budget,
        locked_error=locked,
        marginal_error=np.max(np.abs(lam.sum(axis=(1, 2)) - sol.gri.lam_z)),
    )
    for branch, asset in [(0, "k"), (0, "b"), (1, "b")]:
        errors = euler_summary(sol, branch, asset)
        for stat, value in errors.items():
            report[f"{asset}{branch}_{stat}"] = value

    for key in ["mass_error", "budget_error", "locked_error", "marginal_error"]:
        if report[key] > 1e-8:
            raise ArithmeticError(f"{key} = {report[key]:.3e}")
    return report
