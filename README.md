# BD Axle Overload Pavement Life

**How many years of highway pavement life do overloaded truck axles steal — and what buys them back?**

A screening-level model for Bangladesh highways. A truck axle only modestly above the
legal 80 kN does *several times* the pavement damage (the classic fourth-power law), so a
minority of severely overloaded axles can consume a pavement's design capacity years early.
This tool quantifies that life loss, compares enforcement vs overlay scenarios, propagates
uncertainty with a seeded Monte Carlo, ranks what matters most, and screens a synthetic
portfolio of highway segments by remaining life.

**Live demo:** https://heijahid.github.io/bd-axle-overload-pavement-life/
(self-contained `index.html`, no external assets — or just open the file in a browser.)

> **Data honesty:** every traffic mix, preset and segment in this repository is
> **illustrative / synthetic**. No number here is a measured Bangladesh statistic.
> Replace the inputs with weigh-in-motion / axle-load survey data for a real corridor.

## Why this matters in Bangladesh

Overloaded trucks are a widely recognised problem on Bangladesh's national highways:
axle-load enforcement at weighbridges is uneven, and freight is often loaded by volume
rather than by legal axle weight. Pavements, however, are designed for a fixed budget of
equivalent standard axles (ESAL). When actual axle loads exceed the design assumption,
that budget is spent early — the road reaches the end of its structural life years before
its design life, and rehabilitation money has to be found sooner. This tool makes that
trade-off visible in years, so an engineer, student or policymaker can ask: *is it cheaper
to enforce axle loads, or to keep rebuilding the road early?*

## Method

Screening-level, transparent, and identical in the Python model and the web demo.

**Load equivalency (fourth-power approximation).** Damage from an axle of load `P`
relative to the standard 80 kN single axle:

```
LEF(P) = (P / 80 kN) ^ exponent        exponent = 4 by default (editable)
```

So a 95 kN axle ≈ 1.99×, 110 kN ≈ 3.57×, and 130 kN ≈ 6.97× the damage of a legal axle.
Real AASHTO load equivalency factors also vary with pavement structure (structural
number) and terminal serviceability — the fourth-power form is the classic screening
approximation, not a design value.

**Damage multiplier.** With axle classes (legal / mild / moderate / severe, loads and
shares editable, shares normalised if they do not sum to 100%):

```
multiplier = Σ share_i × LEF_i          (= 1.0 if every axle is legal)
annual ESAL (actual) = trucks/day × 365 × legal ESAL/truck × multiplier
```

**Pavement life with traffic growth** `g` (fraction/yr). Cumulative ESAL after `t` years
is a geometric series, solved in closed form:

```
cumulative(t) = A × ((1+g)^t − 1) / g        (A × t when g = 0)
life          = ln(1 + capacity × g / A) / ln(1+g)
```

Outputs: damage multiplier, annual ESAL (legal vs actual), life all-legal vs actual,
life lost (years and %), % of capacity consumed after the years already in service,
and remaining life.

**Scenarios.** Do nothing · enforcement halves the overloaded shares (moved to legal) ·
strict enforcement removes 90% of overload · structural overlay (+50% capacity) ·
strict enforcement + overlay. Each reports life and years gained.

**Monte Carlo (seeded, reproducible).** Uncertainty in the exponent (triangular
3.5–4.5), traffic growth (±1.5 percentage points), trucks/day (±15%), and axle shares
(lognormal jitter, renormalised). Reports P(life < design life), median, P10 and P90
life. Python default: 5,000 samples, seed `20261227`; the demo runs 3,000 samples with
its own seeded RNG, so its percentiles differ in the second decimal.

**Sensitivity.** One-at-a-time perturbations (exponent ±0.5, growth ±1 pp, trucks/day
±15%, capacity ±20%, legal ESAL/truck ±15%, overloaded share ×0.75/×1.25), ranked by
life swing — a tornado chart in the demo.

**Synthetic segment portfolio.** Ten invented segments (Segment A–J) in
`synthetic_segments.csv`, ranked by remaining life. **Synthetic** — not real highways.

## Worked example (computed by `pavement.py`)

Illustrative "typical screening case": capacity 75M ESAL, design life 20 yr,
2,500 trucks/day, 2.5 legal ESAL/truck, growth 5%/yr, 6 years already in service.

| Axle class | Load | Share | LEF | Share of damage |
|---|---|---|---|---|
| Legal | 80 kN | 55% | 1.00 | 27.5% |
| Mild overload | 95 kN | 25% | 1.99 | 24.9% |
| Moderate overload | 110 kN | 13% | 3.57 | 23.2% |
| Severe overload | 130 kN | 7% | 6.97 | 24.4% |

Note the punchline: the 7% severe class causes about a quarter of all damage.

- **Damage multiplier: ×2.000** vs all-legal traffic
- Annual ESAL: 2.28M legal vs **4.56M actual**
- Pavement life: **19.93 yr all-legal → 12.30 yr actual**
- **Life lost to overload: 7.63 years (38.3%)**
- Capacity consumed after 6 years: **41.4%** · remaining life: **6.30 yr**

### Scenarios for the worked example

| Scenario | Life (yr) | Gain vs do nothing (yr) |
|---|---|---|
| Do nothing | 12.30 | — |
| Enforcement halves overload | 15.17 | +2.87 |
| Strict enforcement (90% of overload removed) | 18.73 | +6.44 |
| Structural overlay (+50% capacity) | 16.46 | +4.17 |
| Strict enforcement + overlay | 24.10 | +11.81 |

Enforcement alone recovers most of the lost life; combining it with an overlay pushes
life beyond the original 20-year design life.

### Monte Carlo for the worked example

5,000 samples, seed 20261227: **P(life < 20 yr design life) = 100.0%**,
median life **12.24 yr**, P10 **10.88 yr**, P90 **13.74 yr**. Under the stated
uncertainties the shortfall is not a close call.

### Sensitivity for the worked example (ranked)

| Driver | Life range (yr) | Swing (yr) |
|---|---|---|
| Design capacity (±20%) | 10.36–14.07 | 3.71 |
| Trucks per day (±15%) | 11.05–13.87 | 2.81 |
| Legal ESAL per truck (±15%) | 11.05–13.87 | 2.81 |
| Axle-load exponent (±0.5) | 11.21–13.38 | 2.17 |
| Overloaded share (×0.75 / ×1.25) | 11.75–13.06 | 1.31 |
| Traffic growth (±1 pp/yr) | 11.78–12.88 | 1.11 |

### Synthetic segments, ranked by remaining life (shortest first)

| Segment | Multiplier | Life (yr) | Remaining (yr) | Capacity consumed |
|---|---|---|---|---|
| Segment D | ×2.18 | 7.16 | 0.00 | 114.2% (exceeded) |
| Segment B | ×2.31 | 6.95 | 0.95 | 84.1% |
| Segment E | ×2.44 | 8.00 | 1.00 | 84.8% |
| Segment J | ×2.48 | 6.09 | 1.09 | 79.5% |
| Segment H | ×2.22 | 9.18 | 5.18 | 37.9% |
| Segment G | ×1.85 | 12.30 | 6.30 | 41.7% |
| Segment F | ×1.73 | 22.42 | 10.42 | 42.6% |
| Segment A | ×1.82 | 16.05 | 11.05 | 24.0% |
| Segment I | ×1.41 | 32.01 | 18.01 | 32.5% |
| Segment C | ×1.54 | 27.50 | 24.50 | 6.9% |

## Usage

**Web demo:** open `index.html` (or the live link above). Three illustrative presets —
*Lightly overloaded*, *Typical screening case*, *Severe overload* — then edit any input;
KPIs, cumulative-damage chart, damage-contribution bars, scenario table, Monte Carlo
histogram, sensitivity tornado and segment ranking update live.

**Python (standard library only):**

```bash
python3 pavement.py              # worked example, scenarios, Monte Carlo, sensitivity
python3 pavement.py --segments   # synthetic segment ranking
python3 pavement.py --json       # machine-readable output
python3 -m unittest -v           # 28 unit tests
```

```python
import pavement as pv

case = pv.PavementCase(capacity_m_esal=75, trucks_per_day=2500,
                       legal_esal_per_truck=2.5, growth_pct_per_year=5,
                       years_in_service=6)   # default illustrative axle mix
print(pv.analyse(case)["life_years_actual"])   # 12.2956...
print(pv.scenarios(case)[2])                    # strict enforcement
print(pv.monte_carlo(case, samples=5000, seed=20261227))
```

## Files

| File | Purpose |
|---|---|
| `index.html` | Self-contained interactive demo (same formulas as Python) |
| `pavement.py` | Tested screening model + CLI (stdlib only) |
| `test_pavement.py` | 28 unit tests, incl. CSV/embedded-data consistency |
| `synthetic_segments.csv` | Clearly-labelled synthetic segment portfolio |
| `README.md` | This document |
| `LICENSE` | MIT |

## Limitations

- **Screening only.** The fourth-power LEF ignores pavement structure, axle configuration
  (single/tandem/tridem), tyre pressure, climate/moisture, subgrade strength, and
  maintenance history. Real AASHTO LEFs depend on structural number and terminal
  serviceability.
- One representative axle mix and one ESAL/truck value stand in for a whole vehicle
  fleet; directional/lane distribution is folded into the inputs, not modelled.
- Growth is a constant compound rate; capacity is a single ESAL budget with no
  deterioration curve, roughness model, or cost analysis.
- Monte Carlo ranges are stated screening assumptions, not fitted distributions.
- All presets and segments are illustrative/synthetic — not measured Bangladesh data.

**Disclaimer:** educational/screening tool. It is **not** a substitute for AASHTO
pavement design, mechanistic-empirical analysis, or Roads and Highways Department (RHD)
design standards and site investigation.

## References

- AASHTO, *Guide for Design of Pavement Structures* — ESAL concept and load
  equivalency factors.
- AASHO Road Test (1958–1960) — origin of the fourth-power damage relationship between
  axle load and pavement performance.
- Standard pavement-engineering treatments of the fourth-power law and equivalent
  single axle load (ESAL) accumulation under traffic growth.

## License

MIT — see `LICENSE`.
