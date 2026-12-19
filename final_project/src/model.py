"""Household policies and stationary holdings at given prices."""

from dataclasses import dataclass

import numpy as np
import scipy.sparse as sp
from numba import njit


# 1. Parameters and grids
@dataclass(frozen=True)
class EconomicParameters:
    beta: float = 0.9309259084629996  # discount factor
    lambda_: float = 0.08909190912437809  # probability of trading capital
    R_b: float = 0.97  # gross bond return
    r_bar: float = 0.05  # mean net capital return
    y_bar: float = 0.4709992940007061  # mean earnings
    rho_h: float = 0.91  # persistence of log productivity
    sigma: float = (1 - 0.181) * 0.92  # unconditional standard deviation
    delta: float = 0.5  # relative spread of the two returns
    rho_r: float | None = 0.6  # None for the one-state benchmark


@dataclass(frozen=True)
class NumericalParameters:
    na: int = 110  # same number of points for b, k and total saving
    nh: int = 11  # productivity states
    amax: float = 100_000  # upper bound of the main grid
    crit_pol: float = 1e-8
    crit_dist: float = 5e-13
    maxiter: int = 5_000  # household problem
    maxiter_dist: int = 20_000
    check_every: int = 5  # compare two consecutive policies every fifth step


def return_process(par):
    # Constant and risky returns 
    if par.rho_r is None:       
        return np.array([par.r_bar]), np.ones((1, 1))

    r = par.r_bar * np.array([1 - par.delta, 1 + par.delta])      
    p = (1 + par.rho_r) / 2
    Gamma = np.array([[p, 1 - p], [1 - p, p]])

    return r, Gamma


def income_transition(rho, nh):
    # Rouwenhorst recursion for log productivity
    if nh == 1:
        return np.ones((1, 1))
    p = (1 + rho) / 2
    Phi = np.array([[p, 1 - p], [1 - p, p]])
    for n in range(3, nh + 1):
        old = Phi
        Phi = np.zeros((n, n))
        Phi[:-1, :-1] += p * old
        Phi[:-1, 1:] += (1 - p) * old
        Phi[1:, :-1] += (1 - p) * old
        Phi[1:, 1:] += p * old
        Phi[1:-1] *= 0.5

    return Phi


def stationary_income(Phi, maxiter):
    # Iterate a row vector of probabilities until lam_h @ Phi = lam_h.
    nh = len(Phi)
    lam_h = np.ones(nh) / nh
    for _ in range(maxiter):
        lam_new = lam_h @ Phi
        if np.max(np.abs(lam_new - lam_h)) < 1e-11:
            return lam_new
        lam_h = lam_new
    raise RuntimeError("Income distribution did not converge.")


def income_process(par, mpar):
    Phi = income_transition(par.rho_h, mpar.nh)
    lam_h = stationary_income(Phi, mpar.maxiter_dist)
    if mpar.nh == 1:
        return np.ones(1), Phi, lam_h

    # sigma is the unconditional standard deviation of log h. Normalize levels so E[h] = 1.
    logh = np.linspace(-1, 1, mpar.nh)
    mean = np.sum(lam_h * logh)
    var = np.sum(lam_h * (logh - mean) ** 2)
    h = np.exp(logh * (par.sigma / np.sqrt(var)))
    return h / np.sum(lam_h * h), Phi, lam_h


def asset_grid(mpar):
    # Nodes are closer together near the borrowing constraint.
    v = np.linspace(0, np.log(1 + np.log(1 + mpar.amax)), mpar.na)
    return np.exp(np.exp(v) - 1) - 1


@dataclass(frozen=True)
class Grids:
    a: np.ndarray  # common nodes for b and k
    y: np.ndarray  # earnings y_bar * h
    r: np.ndarray  # net capital return in each joint state
    Pi: np.ndarray  # transition from z today (row) to z tomorrow (column)
    lam_z: np.ndarray  # stationary probabilities


def make_grids(par, mpar):
    if mpar.na < 2 or mpar.amax <= 0 or mpar.nh < 1:
        raise ValueError("Check the grid dimensions and upper bound.")
    h, Phi, lam_h = income_process(par, mpar)
    r, Gamma = return_process(par)
    a = asset_grid(mpar)

    # The first nh states have r_L, the next nh have r_H.
    y = np.tile(par.y_bar * h, len(r))
    rates = np.repeat(r, mpar.nh)
    Pi = np.kron(Gamma, Phi)
    lam_z = np.tile(lam_h, len(r)) / len(r)
    return Grids(a, y, rates, Pi, lam_z)


# 2. Household problem and endogenous grid method
def expected(V, Pi):
    # Each column contains all shock states at a fixed (k, b).
    nz = len(Pi)
    EV = Pi @ V.reshape(nz, -1)
    return EV.reshape(V.shape)


def average(X, par):
    # Index 0 is an adjuster, index 1 a non-adjuster.
    return par.lambda_ * X[0] + (1 - par.lambda_) * X[1]


def guess(gri):
    # Initial marginal values from the IKC two-account calibration.
    k, b = gri.a[:, None], gri.a[None, :]
    Wb = 1 / (0.05 * k + 0.2 * b + 0.2 * gri.y[:, None, None])
    Wk = 0.8 * Wb + 1 / (0.5 + 0.06 * k)
    return Wb, Wk


@njit
def bracket(x, grid):
    # Outside the grid, extrapolate using the first or last interval.
    if x < grid[0]:
        i = 0
    elif x > grid[-2]:
        i = len(grid) - 2
    else:
        i = max(0, np.searchsorted(grid, x) - 1)
    w = (grid[i + 1] - x) / (grid[i + 1] - grid[i])
    return i, w


@njit
def interp(x, grid, values):
    i, w = bracket(x, grid)
    return w * values[i] + (1 - w) * values[i + 1]


@njit
def interp2(F, i, j, u, v):
    # Four corners of a cell in the (k, b) plane. u and v are the two lower weights.
    return (
        u * v * F[i, j]
        + u * (1 - v) * F[i, j + 1]
        + (1 - u) * v * F[i + 1, j]
        + (1 - u) * (1 - v) * F[i + 1, j + 1]
    )


@njit
def saving_rule(ctilde, y, a):
    # Invert mtilde = saving + consumption to get saving as a function of cash.
    mtilde = a + ctilde
    m = y + a
    G = np.empty_like(a)
    for i in range(len(a)):
        G[i] = max(0.0, interp(m[i], mtilde, a))  # zero borrowing limit
    return m - G, G


@njit
def portfolio_split(Xb, Xk, a):
    # Hold k' fixed and find the b' at which 1/J_b = 1/J_k.
    stilde = np.empty_like(a)
    for i, k in enumerate(a):
        b = interp(0.0, Xb[i] - Xk[i], a)
        stilde[i] = b + k

    # Invert s(k') and impose both non-negativity constraints.
    K, B, C = np.empty_like(a), np.empty_like(a), np.empty_like(a)
    X = np.minimum(Xb, Xk)  # higher marginal value determines consumption at a corner
    for l, s in enumerate(a):
        k = max(0.0, interp(s, stilde, a))
        B[l] = max(0.0, s - k)
        K[l] = s - B[l]
        i, u = bracket(K[l], a)
        j, v = bracket(B[l], a)
        C[l] = interp2(X, i, j, u, v)
    return C, B, K


@njit
def adjuster(Xb, Xk, y, a):
    # First split each s into b' and k', then solve for total saving.
    ctilde, b_of_s, k_of_s = portfolio_split(Xb, Xk, a)
    C, S = saving_rule(ctilde, y, a)
    B, K = np.empty_like(a), np.empty_like(a)
    for i, s in enumerate(S):
        B[i] = interp(s, a, b_of_s)
        K[i] = interp(s, a, k_of_s)
    return C, B, K


@njit
def non_adjuster(Xb, Xk, y, a):
    # Capital rolls over. Solve one bond problem for each k'.
    C, B, X = np.empty_like(Xb), np.empty_like(Xb), np.empty_like(Xb)
    for i in range(len(a)):
        C[i], B[i] = saving_rule(Xb[i], y, a)
        for j in range(len(a)):
            X[i, j] = interp(B[i, j], a, Xk[i])  # 1 / J_k at the chosen b'
    return C, B, X


@njit
def total_wealth(F, a):
    # Adjusters can pool capital and bonds at unit price.
    out = np.empty((len(a), len(a)))
    for i, k in enumerate(a):
        for j, b in enumerate(a):
            out[i, j] = interp(k + b, a, F)
    return out


@njit
def opening_wealth(F, r, R_b, a):
    # The table F is indexed by balances after interest. Evaluate at ((1+r)k, R_b b).
    out = np.empty_like(F)
    for i, k in enumerate(a):
        ik, u = bracket((1 + r) * k, a)
        for j, b in enumerate(a):
            ib, v = bracket(R_b * b, a)
            out[i, j] = interp2(F, ik, ib, u, v)
    return out


def inverse_marginals(Wb, Wk, par, gri):
    Jb = par.beta * expected(Wb, gri.Pi)
    Jk = par.beta * expected(Wk, gri.Pi)
    return 1 / Jb, 1 / Jk  # log utility, u'(x) = 1/x


def policy_tables(Xb, Xk, par, gri):
    # C[0, m, i, j] is consumption with access at (z_m, k_i, b_j).
    C = np.empty((2,) + Xb.shape)
    B, K = np.empty_like(C), np.empty_like(C)
    X = np.empty_like(Xk)
    for m in range(len(gri.y)):
        y = gri.y[m]
        r = gri.r[m]
        Ca, Ba, Ka = adjuster(Xb[m], Xk[m], y, gri.a)
        Cn, Bn, Xn = non_adjuster(Xb[m], Xk[m], y, gri.a)

        C[0, m] = opening_wealth(total_wealth(Ca, gri.a), r, par.R_b, gri.a)
        B[0, m] = opening_wealth(total_wealth(Ba, gri.a), r, par.R_b, gri.a)
        K[0, m] = opening_wealth(total_wealth(Ka, gri.a), r, par.R_b, gri.a)

        C[1, m] = opening_wealth(Cn, r, par.R_b, gri.a)
        B[1, m] = opening_wealth(Bn, r, par.R_b, gri.a)
        K[1, m] = (1 + r) * gri.a[:, None]  # automatic reinvestment
        X[m] = opening_wealth(Xn, r, par.R_b, gri.a)

    return C, B, K, X


def envelope(C, X, par, gri):
    # For non-adjusters X is 1/J_k at the chosen b' (eq. 6).
    Rk = 1 + gri.r[:, None, None]
    Wb_new = average(par.R_b * (1 / C), par)
    Wk_new = par.lambda_ * (Rk * (1 / C[0])) + (1 - par.lambda_) * (Rk * (1 / X))

    return Wb_new, Wk_new


def egm_step(Wb, Wk, par, gri):
    Xb, Xk = inverse_marginals(Wb, Wk, par, gri)
    C, B, K, X = policy_tables(Xb, Xk, par, gri)
    Wb_new, Wk_new = envelope(C, X, par, gri)
    return C, B, K, Wb_new, Wk_new


@dataclass
class Household:
    C: np.ndarray  # consumption x
    B: np.ndarray  # bonds b'
    K: np.ndarray  # capital k'
    Wb: np.ndarray
    Wk: np.ndarray
    it: int
    dist: float


def policy_distance(C, B, K, C0, B0, K0):
    # Check consecutive iterates in both branches, including points at the limit.
    dist_c = np.max(np.abs(C - C0))
    dist_b = np.max(np.abs(B - B0))
    dist_k = np.max(np.abs(K - K0))
    return max(dist_c, dist_b, dist_k)


def check_policies(hh):
    for A in (hh.C, hh.B, hh.K, hh.Wb, hh.Wk):
        if not np.isfinite(A).all():
            raise ArithmeticError("Non-finite policy or marginal value.")
    if hh.C.min() <= 0 or min(hh.B.min(), hh.K.min()) < -1e-9:
        raise ArithmeticError("Infeasible policy.")


def solve_household(par, mpar, gri):
    Wb, Wk = guess(gri)
    for it in range(1, mpar.maxiter + 1):
        C, B, K, Wb, Wk = egm_step(Wb, Wk, par, gri)
        if it > 1 and it % mpar.check_every == 0:
            dist = policy_distance(C, B, K, C0, B0, K0)
            if dist < mpar.crit_pol:
                hh = Household(C, B, K, Wb, Wk, it, dist)
                check_policies(hh)
                return hh
        C0, B0, K0 = C, B, K
    raise RuntimeError("EGM did not converge.")


# 3. Young's method on the two-dimensional asset grid
def lottery(G, grid):
    # w is the weight on the higher node. Clip only in the forward step.
    G = np.clip(G, grid[0], grid[-1])
    i = np.clip(np.searchsorted(grid, G, side="right") - 1, 0, len(grid) - 2)
    w = (G - grid[i]) / (grid[i + 1] - grid[i])
    return i, w


def transition_matrix(B, K, par, gri):
    # Q moves balances conditional on today's shock. Tomorrow's shock is drawn separately.
    nz, na = len(gri.y), len(gri.a)
    idx = np.arange(nz * na * na).reshape(nz, na, na)
    z = np.arange(nz)[:, None, None]
    rows, cols, vals = [], [], []
    # Each branch sends mass to at most four corners in (k', b').
    for branch, prob in enumerate([par.lambda_, 1 - par.lambda_]):
        ik, wk = lottery(K[branch], gri.a)
        ib, wb = lottery(B[branch], gri.a)
        for k, pk in [(ik, 1 - wk), (ik + 1, wk)]:
            for b, pb in [(ib, 1 - wb), (ib + 1, wb)]:
                rows.append(idx.ravel())
                cols.append(idx[z, k, b].ravel())
                vals.append((prob * pk * pb).ravel())

    rows = np.concatenate(rows)
    cols = np.concatenate(cols)
    vals = np.concatenate(vals)
    Q = sp.csr_matrix((vals, (rows, cols)), shape=(idx.size, idx.size))
    Q.eliminate_zeros()
    return Q


def forward_step(lam, QT, Pi):
    # First move balances with the policy lottery, then draw tomorrow's (h, r).
    after_saving = QT @ lam.ravel()
    lam_new = Pi.T @ after_saving.reshape(len(Pi), -1)
    return lam_new.reshape(lam.shape)


def stationary_dist(Q, mpar, gri):
    # Start everyone at zero wealth, with z distributed according to lam_z.
    nz, na = len(gri.y), len(gri.a)
    lam = np.zeros((nz, na, na))
    lam[:, 0, 0] = gri.lam_z
    QT = Q.T.tocsr()
    for it in range(1, mpar.maxiter_dist + 1):
        lam_new = forward_step(lam, QT, gri.Pi)
        dist = np.sum(np.abs(lam_new - lam))  # L1 residual of the current distribution
        if dist < mpar.crit_dist:
            if lam.min() < -1e-14 or abs(lam.sum() - 1) > 1e-9:
                raise ArithmeticError("Invalid distribution.")
            return lam, it, dist
        lam = lam_new
    raise RuntimeError("Young's iteration did not converge.")


# 4. Stationary means and accounting identities
@dataclass
class Solution:
    par: EconomicParameters
    mpar: NumericalParameters
    gri: Grids
    hh: Household
    lam: np.ndarray
    it: int  # distribution iterations
    dist: float


def solve(par, mpar):
    gri = make_grids(par, mpar)
    hh = solve_household(par, mpar, gri)
    Q = transition_matrix(hh.B, hh.K, par, gri)
    lam, it, dist = stationary_dist(Q, mpar, gri)
    return Solution(par, mpar, gri, hh, lam, it, dist)


def projection_losses(sol):
    # Record what is lost when an asset choice lies beyond the last node.
    par, gri, hh, lam = sol.par, sol.gri, sol.hh, sol.lam
    out_k = hh.K - np.clip(hh.K, 0, gri.a[-1])
    out_b = hh.B - np.clip(hh.B, 0, gri.a[-1])
    loss_k = np.sum(lam * average(out_k, par))
    loss_b = np.sum(lam * average(out_b, par))
    outside = np.abs(out_k) + np.abs(out_b) > 1e-10
    mass = np.sum(lam * average(outside, par))

    return mass, loss_k, loss_b


def aggregate(sol):
    par, gri, hh, lam = sol.par, sol.gri, sol.hh, sol.lam
    k, b = gri.a[None, :, None], gri.a[None, None, :]
    r = gri.r[:, None, None]
    k_bar = np.sum(k * lam)
    b_bar = np.sum(b * lam)
    x_bar = np.sum(average(hh.C, par) * lam)
    k_adj = np.sum(hh.K[0] * lam)  # chosen k' conditional on access
    cov = np.sum((r - par.r_bar) * k * lam)

    mass, loss_k, loss_b = projection_losses(sol)

    # At stationarity the projected policies reproduce the opening stocks (eq. 9).
    carried = (1 + par.r_bar) * k_bar + cov
    gap = k_bar - (par.lambda_ * k_adj + (1 - par.lambda_) * carried - loss_k)
    earnings = np.sum(lam * gri.y[:, None, None])
    resources = x_bar - (earnings + (par.R_b - 1) * b_bar + par.r_bar * k_bar + cov - loss_k - loss_b)
    if max(abs(gap), abs(resources)) > 1e-7:
        raise ArithmeticError("The stationary accounts do not balance.")

    return dict(
        k_bar=k_bar,
        b_bar=b_bar,
        x_bar=x_bar,
        k_adj=k_adj,
        cov_rk=cov,
        weighted_rate=par.r_bar + cov / k_bar if k_bar > 0 else np.nan,
        projected_mass=mass,
        loss_k=loss_k,
        loss_b=loss_b,
        stock_gap=gap,
        resource_gap=resources,
    )
