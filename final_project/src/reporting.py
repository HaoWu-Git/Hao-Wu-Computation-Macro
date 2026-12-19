"""CSV files, LaTeX tables and figures."""

import csv
import subprocess

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from .model import return_process

# Replication files used for Table 1 of the write-up.
REVISION = "9f7ce9fb2d2f39e15933c3a7aeda97001a74bdf0"


def pct(x, d=2):
    return f"{100*x:.{d}f}" + r"\%"


def sci(x):
    if x == 0:
        return "0"
    m, k = f"{x:.1e}".split("e")
    power = "10^{" + str(int(k)) + "}"
    if m == "1.0":
        return power
    return m + r"\times" + power


def write_csv(path, rows):
    with path.open("w", encoding="utf8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def write_results(out, check, rows, effects):
    out.mkdir(exist_ok=True, parents=True)
    write_csv(out / "benchmark.csv", [check])
    write_csv(out / "moments.csv", rows)
    write_csv(out / "effects.csv", effects)
    write_log(out, check, rows)


def write_log(out, check, rows):
    with (out / "log.txt").open("w", encoding="utf8") as f:
        f.write(f"Consumption error at zero wealth = {check['x_error']:.2e}\n")
        f.write("  N      U       returns       EGM   Young    policy gap   distribution gap\n")
        for r in rows:
            f.write(f"{r['n']:3d}  {r['cap']:7d}     {r['case']:11} {r['backward_steps']:5d}")
            f.write(f"   {r['forward_steps']:5d}    {r['policy_gap']:.2e}     {r['distribution_gap']:.4e}\n")


def share(row):
    return row["k_bar"] / (row["k_bar"] + row["b_bar"])


# 1. LaTeX commands used in the text
def parameter_values(par, mpar, rows):
    ps = rows[-1]
    rates, gamma = return_process(par)
    lo, hi = rates
    elo, ehi = gamma @ rates
    return dict(
        RevShort=REVISION[:8],
        MeanRate=pct(par.r_bar, 0),
        SafeRate=pct(par.R_b - 1, 0),
        WaitYears=f"{1/par.lambda_:.1f}",
        LowRate=pct(lo, 1),
        HighRate=pct(hi, 1),
        ExpLow=pct(elo, 1),
        ExpHigh=pct(ehi, 1),
        Stay=pct(gamma[0, 0], 0),
        RhoP=f"{ps['rho_r']:.1f}",
        DeltaR=f"{ps['delta']:.1f}",
        NIncome=mpar.nh,
        NGrid=ps["n"],
        UpperGrid=f"{ps['cap']:,}",
        SmallCap=f"{rows[0]['cap']:,}",
        FirstN=rows[0]["n"],
        TolPolicy=sci(mpar.crit_pol),
        TolDist=sci(mpar.crit_dist),
    )


def result_values(check, rows, effects):
    iid, ps = rows[-2:]
    e = effects[-1]
    coverage = min(ps["k0_coverage"], ps["b0_coverage"], ps["b1_coverage"])
    return dict(
        BetaHigh=f"{check['beta_R']:.4f}",
        ExactX=f"{check['consumption']:.6f}",
        MainGap=pct(e["persistent_vs_iid"]),
        ShortGap=pct(e["persistent_vs_iid"], 1),
        RiskDrop=pct(-e["risk_vs_constant"]),
        Bgap=pct(ps["b_bar"] / iid["b_bar"] - 1),
        ShareI=pct(share(iid)),
        ShareP=pct(share(ps)),
        RateW=pct(ps["weighted_rate"], 3),
        Covar=f"{ps['cov_rk']:.6f}",
        MinCoverage=pct(coverage, 5),
        ErrTail=pct(ps["b0_p95"], 2),
        LockTail=pct(ps["b1_p95"], 2),
        SmallGap=pct(effects[-2]["persistent_vs_iid"], 1),
        FirstGap=pct(effects[0]["persistent_vs_iid"], 1),
    )


def write_numbers(out, par, mpar, check, rows, effects):
    vals = parameter_values(par, mpar, rows)
    vals.update(result_values(check, rows, effects))
    with (out / "numbers.tex").open("w", encoding="utf8") as f:
        for name, value in vals.items():
            f.write(r"\newcommand{\%s}{%s}" % (name, value) + "\n")


# 2. Tables
def table(path, fmt, header, body):
    lines = [
        r"\begin{tabular*}{\linewidth}{@{\extracolsep{\fill}}" + fmt + r"@{}}",
        r"\toprule",
        " & ".join(header) + r" \\",
        r"\midrule",
    ]
    for row in body:
        if isinstance(row, str):
            lines.append(row)
        else:
            lines.append(" & ".join(row) + r" \\")
    lines.extend([r"\bottomrule", r"\end{tabular*}"])
    path.write_text("\n".join(lines) + "\n", encoding="utf8")


def parameter_table(out, par):
    delta, rho_r = par.delta, par.rho_r
    table(
        out / "parameters.tex",
        "lll",
        ["Parameter", "Value", "Source"],
        [
            [r"Discount factor $\beta$", f"{par.beta:.6f}", "IKC, HA-two"],
            [r"Adjustment probability $\lambda$", pct(par.lambda_, 3), "IKC, HA-two"],
            [r"Mean earnings $\bar y$", f"{par.y_bar:.6f}", "IKC, HA-two"],
            [r"Utility curvature $\xi$", "1 (log utility)", "IKC, preferences"],
            [r"Gross bond return $R^b$", f"{par.R_b:.3f}", "IKC, liquidity cost"],
            [r"Mean net capital return $\bar r$", pct(par.r_bar, 1), "IKC, real rate"],
            [r"Earnings persistence $\rho_h$", f"{par.rho_h:.2f}", "IKC, earnings"],
            [r"Standard deviation of log earnings", f"{par.sigma:.5f}", "IKC, earnings"],
            r"\addlinespace[3pt]",
            [r"Relative return spread $\delta$", f"0 or {delta:.2f}", "Experiment"],
            [r"Return persistence $\rho_r$ if $\delta>0$", f"0 or {rho_r:.2f}", "Experiment"],
        ],
    )


def holdings_table(out, main):
    header = ["Returns", r"$\bar b$", r"$\bar k$", r"$\bar x$", r"$\bar k/(\bar b+\bar k)$", r"$r^{w}$"]
    body = []
    for name, r in zip(["Constant", "Independent", "Persistent"], main):
        b = f"{r['b_bar']:.4f}"
        k = f"{r['k_bar']:.4f}"
        x = f"{r['x_bar']:.4f}"
        body.append([name, b, k, x, pct(share(r)), pct(r["weighted_rate"], 3)])
    table(out / "levels.tex", "lrrrrr", header, body)


def accounting_table(out, main, effect):
    iid, ps = main[1:]
    body = []
    for label, k, term in [
        (r"Adjusters' mean capital choice $\bar k^a$", "k_adj", "active"),
        (r"Covariance $\mathrm{Cov}_{D}(r,k)$", "cov_rk", "locked"),
        (r"Projection loss $L_k$", "loss_k", "boundary"),
    ]:
        contribution = f"${effect[term]:+.6f}$"
        body.append([label, f"{iid[k]:.6f}", f"{ps[k]:.6f}", contribution])
    body.append(r"\midrule")
    change = f"${effect['delta_k_bar']:+.6f}$"
    body.append([r"Mean capital $\bar k$", f"{iid['k_bar']:.6f}", f"{ps['k_bar']:.6f}", change])
    header = ["Moment", "Independent", "Persistent", r"Term in $\Delta\bar k$"]
    table(out / "accounting.tex", "lrrr", header, body)


def error_table(out, ps):
    body = []
    for label, key in [
        (r"Capital $k'$, adjusters", "k0"),
        (r"Bonds $b'$, adjusters", "b0"),
        (r"Bonds $b'$, non-adjusters", "b1"),
    ]:
        mean = pct(ps[key + "_mean"], 3)
        p95 = pct(ps[key + "_p95"], 3)
        largest = pct(ps[key + "_max"], 3)
        body.append([label, mean, p95, largest])
    table(
        out / "errors.tex",
        "lrrr",
        ["Decision", "Mean", "95th percentile", "Maximum"],
        body,
    )


# 3. Compare mean capital on the four grids
def figure(out, rows, effects):
    iid = [r["k_bar"] for r in rows if r["case"] == "iid"]
    persistent = [r["k_bar"] for r in rows if r["case"] == "persistent"]
    y = list(reversed(range(len(effects))))

    plt.rcParams.update({"font.family": "serif", "mathtext.fontset": "cm", "font.size": 10})
    fig, ax = plt.subplots(figsize=(6.3, 2.6))
    fig.subplots_adjust(left=0.26, right=0.83, top=0.76, bottom=0.23)
    ax.hlines(y, iid, persistent, color="0.4", lw=1)
    ax.plot(iid, y, "ko", mfc="white", label="Independent")
    ax.plot(persistent, y, "kD", ms=5, label="Persistent")
    ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1.12), ncol=2, frameon=False)

    ax.set_ylim(-0.5, len(y) - 0.5)
    ax.set_yticks([])
    ax.set_xlabel(r"Mean capital holdings, $\bar{k}$")
    ax.grid(axis="x", color="0.88", linewidth=0.6)
    ax.set_axisbelow(True)
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.set_xlim(0.95, 1.4)

    # Put N and U to the left of each pair and its percentage change to the right.
    for x, name in [(-0.34, "$N$"), (-0.14, "$U$"), (1.16, "Change")]:
        ax.text(x, 1.06, name, transform=ax.transAxes, ha="center")
    pos = ax.get_yaxis_transform()
    for j, row in enumerate(effects):
        ax.text(-0.34, y[j], row["n"], transform=pos, ha="center", va="center")
        ax.text(-0.14, y[j], f"{row['cap']:,}", transform=pos, ha="center", va="center")
        ax.text(1.16, y[j], f"{row['persistent_vs_iid']:+.1%}", transform=pos, ha="center", va="center")
    fig.savefig(out / "persistence.pdf", metadata={"CreationDate": None})
    plt.close(fig)


def render(out, par, mpar, check, rows, effects):
    tables = out / "tables"
    figures = out / "figures"
    tables.mkdir(exist_ok=True)
    figures.mkdir(exist_ok=True)

    # The last grid supplies the three rows of Table 3.
    main = rows[-3:]
    write_numbers(tables, par, mpar, check, rows, effects)
    parameter_table(tables, par)
    error_table(tables, main[-1])
    holdings_table(tables, main)
    accounting_table(tables, main, effects[-1])
    figure(figures, rows, effects)


def compile_pdf(folder):
    # Run twice for the equation and table references.
    for _ in range(2):
        subprocess.run(
            ["pdflatex", "-halt-on-error", "-interaction=nonstopmode", "project.tex"], cwd=folder, check=True
        )


def plot_policies(out, sol):
    # At k = 0, the current return changes expectations but not cash on hand.
    mid = sol.mpar.nh // 2
    states = [mid, mid + sol.mpar.nh]
    gri, hh = sol.gri, sol.hh
    take = gri.a <= 3
    fig, ax = plt.subplots(1, 2, figsize=(9, 3.6), constrained_layout=True)
    for m, style in zip(states, ["-", "--"]):
        label = f"r = {gri.r[m]:.1%}"
        ax[0].plot(gri.a[take], hh.K[0, m, 0, take], style, label=label)
        ax[1].plot(gri.a[take], hh.B[0, m, 0, take], style, label=label)
    for panel, title in zip(ax, ["Capital choice, $k'$", "Bond choice, $b'$"]):
        panel.set(xlabel="Opening bonds, $b$", title=title)
        panel.legend(frameon=False)
    fig.savefig(out / "policies.pdf", metadata={"CreationDate": None, "ModDate": None})
    plt.close(fig)
