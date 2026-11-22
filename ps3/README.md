# Problem Set 3 — Heterogeneous Agents and Aggregate Risk

**Course:** Computational Macro, HWS 2026 — University of Mannheim  
**Team members:** Hao Wu & Ziyi Feng

## Files

- `derivations.pdf` — Part 1: derivation and interpretation of the aggregate Euler equation (to be prepared and submitted separately).
- `ps3_template_final_corrected.ipynb` — Parts 2 and 3: code, numerical results, figures, and diagnostics.
- `README.md` — instructions and short answers to the discussion questions.

## Short answers — Part 2: CARA economy

**2.1(d) — Accuracy of the heterogeneous-agent solution.**  
The Reiter solution reproduces the five-equation PRANC aggregate dynamics almost exactly. At the baseline grid ($N_a=80$, $N_e=5$), the two solvers have nearly identical steady states and impulse responses. The maximum absolute differences are below 0.00001 percentage points for capital, consumption, and output. The cash-on-hand CDF is somewhat affected by the finite grid, but this barely changes the aggregate results. In 2.1(a), Reiter uses the $\beta$ calibrated by PRANC ($0.97470849$); it does not independently calibrate $\beta$.

**2.2(b) — Changing the asset grid.**  
Increasing $N_a$ from 40 to 120 makes the cash-on-hand distribution smoother and raises the number of variables from 401 to 1201, while the aggregate IRFs remain almost unchanged. With $N_e=5$ fixed, the computed interest rate stays around $4.0001184\%$ for all three asset grids. Its small difference from the PRANC target of $4\%$ is mainly associated with the discrete income grid, not with $N_a$.

**2.2(c) — How computation time scales.**  
In the saved run, Jacobian computation increases from 0.684 to 2.480 seconds (3.63 times) as the system grows from 401 to 1201 variables, which is close to linear scaling. Klein's step increases from 0.300 to 13.371 seconds (44.59 times), substantially faster than linear; the dense matrix decomposition has roughly cubic computational scaling. Tripling the dimension suggests about 27 times the work theoretically, but observed timing ratios vary with hardware, libraries, and workload. The notebook prints timings and ratios for each run.

**2.2(e) — Changing the income grid.**  
At fixed $N_a=80$, the computed rate decreases from $4.0002362\%$ for $N_e=3$ to $4.0001184\%$ for $N_e=5$ and $4.0000593\%$ for $N_e=9$. The relevant mechanism is the precautionary-saving term $P_{t+1}$ in the aggregate Euler equation. Even when the unconditional income variance is held fixed, the discrete approximation changes the distribution of conditional income shocks and hence saving demand at a fixed $\beta$.

**2.3(b) — Why recalibrate $\beta$?**  
Higher income risk strengthens precautionary saving. If $\beta$ were held fixed, households would want to hold more assets, changing the equilibrium interest rate. The calibration therefore lowers $\beta$ as risk increases to retain the same steady-state $r=4\%$ and $Y=1$.

**2.3(c) — Effect of income risk on dynamics.**  
The effect on CARA aggregate dynamics is small: moving from $\sigma_e=0$ to $0.3$ changes consumption on impact from 0.55324% to 0.54090% and the capital peak from 1.02459% to 1.03983%. The maximum differences over the IRFs are 0.015242 percentage points for capital, 0.012341 for consumption, and 0.005487 for output. Recalibration offsets the steady-state saving effect, although the precautionary term still affects responses following the shock.

## Short answers — Part 3: CRRA economy

**3.2(a)–(b) — Steady state and distribution.**  
At the baseline risk level, $\beta=0.97352122$ and $\beta R=1.01246207$. The fraction *choosing* zero next-period assets is 1.54877%, whereas the stationary *mass currently at* $a=0$ is 5.599197%; these measure different things. The mass at the upper grid boundary ($a=300$) is only 0.00000660%, so the upper endpoint has negligible weight. The policy and asset-distribution plots are in the notebook.

**3.3(b) — Comparison with RBC.**  
The CRRA heterogeneous-agent economy is close to the RBC benchmark at baseline income risk. Consumption rises by 0.54369% on impact, compared with 0.54479% in RBC; capital peaks at 1.04384%, compared with 1.05125%. The maximum absolute gaps are 0.01344 percentage points for capital, 0.00301 for consumption, and 0.00484 for output. Heterogeneity and borrowing constraints matter, but their aggregate effects are small here.

**3.4(b) — Which income-risk case differs most from RBC?**  
The $\sigma_e=0.3$ economy differs most. Consumption responds *more* on impact (0.57016% versus 0.54479% in RBC), while capital accumulates *less* (peak 0.98665% versus 1.05125%). At this risk level, 9.27154% of households choose the borrowing limit. Low-asset or constrained households have higher marginal propensities to consume, so the productivity shock generates a stronger consumption response and leaves less for capital accumulation. The maximum capital IRF gap rises to 0.07764 percentage points, compared with 0.01344 at $\sigma_e=0.1$ and 0.00644 at $\sigma_e=0$.

**3.4(c) — Why is zero income risk not RBC?**  
Even with $\sigma_e=0$, households differ by age and accumulated wealth. Households die, newborns enter with zero assets, and surviving cohorts have different saving histories and annuity returns. Consequently there is still an asset distribution, unlike in a representative-agent economy. In the zero-risk case, $\beta R\approx1.01370$, so an unconstrained survivor's consumption grows over the life cycle.

## Use of AI tools

AI helped generate the code. We remain responsible for understanding the code, explaining the derivations, and verifying the submitted results.
