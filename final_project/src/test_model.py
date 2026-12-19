"""Numerical checks on a small grid."""

import csv
import unittest
from dataclasses import replace
from pathlib import Path

import numpy as np
from threadpoolctl import threadpool_limits

from src.main import benchmark, checks, compare, solve_cases
from src.model import (
    EconomicParameters,
    NumericalParameters,
    aggregate,
    lottery,
    make_grids,
    return_process,
    solve,
    transition_matrix,
)

ROOT = Path(__file__).resolve().parents[1]


class TestHousehold(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.par = EconomicParameters()
        cls.mpar = NumericalParameters(na=36, nh=3, amax=10_000)
        with threadpool_limits(limits=1):
            cls.sol = solve(cls.par, cls.mpar)

    def test_no_saving(self):
        with threadpool_limits(limits=1):
            check = benchmark()
        self.assertLess(check["beta_R"], 1)
        self.assertAlmostEqual(check["consumption"], self.par.y_bar, places=11)
        self.assertAlmostEqual(check["zero_mass"], 1, places=12)

    def test_markov_chains(self):
        r, Gamma = return_process(self.par)
        np.testing.assert_allclose([0.5, 0.5] @ Gamma, [0.5, 0.5])
        np.testing.assert_allclose(Gamma @ r, [0.035, 0.065])
        gri = make_grids(self.par, self.mpar)
        np.testing.assert_allclose(gri.Pi.sum(axis=1), 1.0)
        np.testing.assert_allclose(gri.lam_z @ gri.Pi, gri.lam_z, atol=1e-10, rtol=0)
        np.testing.assert_allclose(gri.Pi @ gri.r, np.repeat(Gamma @ r, self.mpar.nh))
        self.assertAlmostEqual(gri.lam_z @ gri.y, self.par.y_bar)

    def test_budget_constraints(self):
        par, gri, hh = self.sol.par, self.sol.gri, self.sol.hh
        k, b = gri.a[None, :, None], gri.a[None, None, :]
        r = gri.r[:, None, None]
        m = par.R_b * b + r * k + gri.y[:, None, None]
        np.testing.assert_allclose(hh.C[0] + hh.B[0] + hh.K[0], m + k, atol=1e-9, rtol=0)
        np.testing.assert_allclose(hh.C[1] + hh.B[1], m - r * k, atol=1e-9, rtol=0)
        np.testing.assert_allclose(hh.K[1] - (1 + r) * k, 0.0, atol=1e-12)

    def test_covariance(self):
        par, gri = self.sol.par, self.sol.gri
        r, k = gri.r[:, None, None], gri.a[None, :, None]
        row = aggregate(self.sol)
        revenue = np.sum(self.sol.lam * r * k)
        self.assertAlmostEqual(row["cov_rk"], revenue - par.r_bar * row["k_bar"], places=12)
        self.assertAlmostEqual(row["weighted_rate"], revenue / row["k_bar"], places=12)

    def test_redundant_labels(self):
        par = replace(self.par, delta=0, rho_r=None)
        with threadpool_limits(limits=1):
            one = aggregate(solve(par, self.mpar))
            two = aggregate(solve(replace(par, rho_r=0.6), self.mpar))
        for key in ("k_bar", "b_bar", "x_bar"):
            self.assertAlmostEqual(one[key], two[key], places=8)

    def test_lottery(self):
        grid = np.array([0.0, 1.0, 3.0])
        G = np.array([-0.1, 0.0, 0.4, 1.0, 2.5, 3.0, 3.1])
        i, w = lottery(G, grid)
        self.assertTrue(np.all((0 <= w) & (w <= 1)))
        np.testing.assert_allclose((1 - w) * grid[i] + w * grid[i + 1], np.clip(G, 0, 3))

    def test_policy_chain(self):
        hh, gri, lam = self.sol.hh, self.sol.gri, self.sol.lam
        Q = transition_matrix(hh.B, hh.K, self.par, gri)
        self.assertGreaterEqual(Q.data.min(), 0.0)
        np.testing.assert_allclose(Q.sum(axis=1), 1.0, atol=1e-12, rtol=0)
        # Mean holdings under the lottery equal the policy after projection.
        for G, grid in [(hh.K, gri.a[None, :, None]), (hh.B, gri.a[None, None, :])]:
            nodes = np.broadcast_to(grid, lam.shape)
            policy = np.clip(G, 0, gri.a[-1])
            target = self.par.lambda_ * policy[0] + (1 - self.par.lambda_) * policy[1]
            np.testing.assert_allclose(Q @ nodes.ravel(), target.ravel(), atol=1e-10, rtol=0)

    def test_stationary_distribution(self):
        hh, gri, lam = self.sol.hh, self.sol.gri, self.sol.lam
        Q = transition_matrix(hh.B, hh.K, self.par, gri)
        moved = (Q.T @ lam.ravel()).reshape(len(gri.r), -1)
        new = (gri.Pi.T @ moved).reshape(lam.shape)
        self.assertLess(np.sum(np.abs(new - lam)), self.mpar.crit_dist)

    def test_policy_tolerance(self):
        self.assertLess(self.sol.hh.dist, self.mpar.crit_pol)

    def test_euler_window(self):
        row = checks(self.sol)
        for key in ("b0_coverage", "k0_coverage", "b1_coverage"):
            self.assertGreater(row[key], 0.999)

    def test_first_grid_against_output(self):
        # Solve the first persistent case again and compare it with the saved row.
        with (ROOT / "output/moments.csv").open() as file:
            rows = list(csv.DictReader(file))
        ref = rows[2]
        self.assertEqual(ref["case"], "persistent")
        mpar = NumericalParameters(na=int(ref["n"]), amax=float(ref["cap"]))
        with threadpool_limits(limits=1):
            row = aggregate(solve(self.par, mpar))
        for key in ["k_bar", "b_bar", "x_bar", "weighted_rate"]:
            self.assertAlmostEqual(row[key], float(ref[key]), places=9)

    def test_iid_no_predictive_content(self):
        # At k = 0 the iid return changes neither cash nor expected payoffs.
        par = replace(self.par, rho_r=0.0)
        with threadpool_limits(limits=1):
            sol = solve(par, self.mpar)
        nh = self.mpar.nh
        for G in (sol.hh.C, sol.hh.B, sol.hh.K):
            np.testing.assert_allclose(G[:, :nh, 0, :], G[:, nh:, 0, :], atol=1e-9, rtol=0)

    def test_comparison(self):
        with threadpool_limits(limits=1):
            cases = solve_cases(self.par, self.mpar)
        fixed, iid, persistent = cases["constant"], cases["iid"], cases["persistent"]
        self.assertIsNone(fixed.par.rho_r)
        self.assertEqual(iid.par.rho_r, 0.0)
        np.testing.assert_allclose(iid.gri.r, persistent.gri.r)
        base = aggregate(fixed)
        independent = aggregate(iid)
        serial = aggregate(persistent)
        change = compare(base, independent, serial, self.par, self.mpar)
        total = change["active"] + change["locked"] + change["boundary"]
        self.assertAlmostEqual(total, serial["k_bar"] - independent["k_bar"], places=6)
