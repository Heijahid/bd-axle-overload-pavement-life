#!/usr/bin/env python3
"""Bangladesh highway pavement-life screening under overloaded truck axles.

Screening-level educational model. It estimates how a mix of axle loads
shortens the life of a flexible pavement relative to an all-legal traffic
stream, using the classic fourth-power load-equivalency approximation:

    LEF(P) = (P / 80 kN) ** exponent          (exponent = 4 by default)

where LEF is the load equivalency factor relative to the standard 80 kN
single axle. Real AASHTO load equivalency factors also depend on pavement
structure (structural number) and terminal serviceability, so this tool is a
screening / teaching aid only -- NOT a substitute for AASHTO or Roads and
Highways Department (RHD) pavement design.

All traffic mixes, presets and the segment portfolio in this repository are
illustrative / synthetic. They are not measured Bangladesh statistics.

Standard library only. Run ``python3 pavement.py`` for the worked example,
``python3 pavement.py --json`` for machine-readable output, and
``python3 pavement.py --segments`` for the synthetic segment ranking.
"""

from __future__ import annotations

import argparse
import json
import math
import random
from dataclasses import dataclass, field

REFERENCE_AXLE_KN = 80.0
DEFAULT_EXPONENT = 4.0
LIFE_CAP_YEARS = 200.0  # cap used only when summarising Monte Carlo lives


# --------------------------------------------------------------------------
# Inputs
# --------------------------------------------------------------------------
@dataclass
class AxleClass:
    """One axle-load class. The first class in a list is the legal bucket."""

    name: str
    load_kn: float
    share_pct: float


@dataclass
class PavementCase:
    capacity_m_esal: float = 75.0        # design capacity, million ESAL
    design_life_years: float = 20.0
    trucks_per_day: float = 2500.0
    legal_esal_per_truck: float = 2.5    # ESAL/truck if every axle were legal
    growth_pct_per_year: float = 5.0
    years_in_service: float = 6.0
    exponent: float = DEFAULT_EXPONENT
    classes: list = field(default_factory=lambda: default_classes())

    def validate(self) -> None:
        if self.capacity_m_esal <= 0:
            raise ValueError("capacity_m_esal must be positive")
        if self.design_life_years <= 0:
            raise ValueError("design_life_years must be positive")
        if self.trucks_per_day < 0:
            raise ValueError("trucks_per_day cannot be negative")
        if self.legal_esal_per_truck < 0:
            raise ValueError("legal_esal_per_truck cannot be negative")
        if self.growth_pct_per_year <= -100:
            raise ValueError("growth_pct_per_year must be greater than -100")
        if self.years_in_service < 0:
            raise ValueError("years_in_service cannot be negative")
        if self.exponent <= 0:
            raise ValueError("exponent must be positive")
        if not self.classes:
            raise ValueError("at least one axle class is required")
        for c in self.classes:
            if c.load_kn <= 0:
                raise ValueError(f"axle load must be positive ({c.name})")
            if c.share_pct < 0:
                raise ValueError(f"axle share cannot be negative ({c.name})")
        if sum(c.share_pct for c in self.classes) <= 0:
            raise ValueError("axle shares must sum to more than zero")


def default_classes() -> list:
    """Illustrative axle mix (NOT measured data). Shares sum to 100%."""
    return [
        AxleClass("Legal", 80.0, 55.0),
        AxleClass("Mild overload", 95.0, 25.0),
        AxleClass("Moderate overload", 110.0, 13.0),
        AxleClass("Severe overload", 130.0, 7.0),
    ]


def worked_example_case() -> PavementCase:
    """The 'typical screening case' used in the README and the demo preset."""
    return PavementCase()


# --------------------------------------------------------------------------
# Core mechanics
# --------------------------------------------------------------------------
def load_equivalency_factor(load_kn: float, exponent: float = DEFAULT_EXPONENT,
                            reference_kn: float = REFERENCE_AXLE_KN) -> float:
    """Fourth-power (generalised) LEF relative to the reference axle."""
    if load_kn <= 0 or reference_kn <= 0:
        raise ValueError("axle loads must be positive")
    return (load_kn / reference_kn) ** exponent


def normalised_shares(classes: list) -> list:
    """Shares as fractions summing to 1 (input shares need not sum to 100)."""
    total = sum(c.share_pct for c in classes)
    if total <= 0:
        raise ValueError("axle shares must sum to more than zero")
    return [c.share_pct / total for c in classes]


def damage_multiplier(classes: list, exponent: float = DEFAULT_EXPONENT) -> float:
    """Share-weighted LEF: damage per truck relative to all-legal traffic.

    Equals 1.0 when every axle is at the 80 kN reference load.
    """
    shares = normalised_shares(classes)
    return sum(s * load_equivalency_factor(c.load_kn, exponent)
               for s, c in zip(shares, classes))


def class_damage_contributions(classes: list,
                               exponent: float = DEFAULT_EXPONENT) -> list:
    """Per-class share of total damage; fractions sum to 1."""
    shares = normalised_shares(classes)
    raw = [s * load_equivalency_factor(c.load_kn, exponent)
           for s, c in zip(shares, classes)]
    total = sum(raw)
    if total <= 0:
        raise ValueError("total damage must be positive")
    return [r / total for r in raw]


def annual_esal(trucks_per_day: float, legal_esal_per_truck: float,
                multiplier: float = 1.0) -> float:
    """ESAL in the first year (before growth)."""
    return trucks_per_day * 365.0 * legal_esal_per_truck * multiplier


def cumulative_esal(first_year_esal: float, growth_rate: float,
                    years: float) -> float:
    """Cumulative ESAL over ``years`` (fractional years allowed).

    Geometric series: A * ((1+g)**t - 1) / g, or A*t when g == 0.
    ``growth_rate`` is a fraction (0.05 = 5%/yr).
    """
    if years <= 0 or first_year_esal <= 0:
        return 0.0
    if abs(growth_rate) < 1e-12:
        return first_year_esal * years
    return first_year_esal * ((1.0 + growth_rate) ** years - 1.0) / growth_rate


def life_to_capacity(capacity_esal: float, first_year_esal: float,
                     growth_rate: float) -> float:
    """Years until cumulative ESAL reaches ``capacity_esal``.

    Solves the geometric series in closed form:
    t = ln(1 + C*g/A) / ln(1+g). Returns ``math.inf`` if traffic never
    accumulates the capacity (zero traffic, or shrinking traffic whose
    cumulative total asymptotes below capacity).
    """
    if capacity_esal <= 0:
        return 0.0
    if first_year_esal <= 0:
        return math.inf
    if abs(growth_rate) < 1e-12:
        return capacity_esal / first_year_esal
    argument = 1.0 + capacity_esal * growth_rate / first_year_esal
    if argument <= 0:
        return math.inf
    return math.log(argument) / math.log1p(growth_rate)


# --------------------------------------------------------------------------
# Analysis
# --------------------------------------------------------------------------
def analyse(case: PavementCase) -> dict:
    """Headline results for one case."""
    case.validate()
    g = case.growth_pct_per_year / 100.0
    capacity = case.capacity_m_esal * 1e6
    mult = damage_multiplier(case.classes, case.exponent)
    annual_legal = annual_esal(case.trucks_per_day, case.legal_esal_per_truck)
    annual_actual = annual_esal(case.trucks_per_day,
                                case.legal_esal_per_truck, mult)
    life_legal = life_to_capacity(capacity, annual_legal, g)
    life_actual = life_to_capacity(capacity, annual_actual, g)
    consumed = cumulative_esal(annual_actual, g, case.years_in_service)
    consumed_pct = 100.0 * consumed / capacity if capacity > 0 else math.inf
    remaining = max(0.0, life_actual - case.years_in_service)
    life_lost = life_legal - life_actual
    life_lost_pct = (100.0 * life_lost / life_legal
                     if math.isfinite(life_legal) and life_legal > 0 else 0.0)
    contributions = class_damage_contributions(case.classes, case.exponent)
    shares = normalised_shares(case.classes)
    return {
        "damage_multiplier": mult,
        "annual_esal_legal": annual_legal,
        "annual_esal_actual": annual_actual,
        "life_years_all_legal": life_legal,
        "life_years_actual": life_actual,
        "life_lost_years": life_lost,
        "life_lost_pct": life_lost_pct,
        "capacity_consumed_pct": consumed_pct,
        "remaining_life_years": remaining,
        "capacity_exceeded": consumed_pct >= 100.0,
        "share_sum_pct": sum(c.share_pct for c in case.classes),
        "classes": [
            {
                "name": c.name,
                "load_kn": c.load_kn,
                "share_pct_normalised": 100.0 * s,
                "lef": load_equivalency_factor(c.load_kn, case.exponent),
                "damage_contribution_pct": 100.0 * d,
            }
            for c, s, d in zip(case.classes, shares, contributions)
        ],
    }


def _shift_overload_to_legal(classes: list, keep_fraction: float) -> list:
    """Keep ``keep_fraction`` of each overloaded class's share; move the
    rest into the first (legal) class. Loads are unchanged."""
    if not classes:
        return []
    moved = sum(c.share_pct * (1.0 - keep_fraction) for c in classes[1:])
    out = [AxleClass(classes[0].name, classes[0].load_kn,
                     classes[0].share_pct + moved)]
    out += [AxleClass(c.name, c.load_kn, c.share_pct * keep_fraction)
            for c in classes[1:]]
    return out


def _clone(case: PavementCase, **overrides) -> PavementCase:
    params = {
        "capacity_m_esal": case.capacity_m_esal,
        "design_life_years": case.design_life_years,
        "trucks_per_day": case.trucks_per_day,
        "legal_esal_per_truck": case.legal_esal_per_truck,
        "growth_pct_per_year": case.growth_pct_per_year,
        "years_in_service": case.years_in_service,
        "exponent": case.exponent,
        "classes": [AxleClass(c.name, c.load_kn, c.share_pct)
                    for c in case.classes],
    }
    params.update(overrides)
    return PavementCase(**params)


def scenarios(case: PavementCase) -> list:
    """Policy/rehabilitation scenarios, each with life and gain vs do-nothing."""
    case.validate()
    variants = [
        ("Do nothing", _clone(case)),
        ("Enforcement halves overload",
         _clone(case, classes=_shift_overload_to_legal(case.classes, 0.5))),
        ("Strict enforcement (90% of overload removed)",
         _clone(case, classes=_shift_overload_to_legal(case.classes, 0.1))),
        ("Structural overlay (+50% capacity)",
         _clone(case, capacity_m_esal=case.capacity_m_esal * 1.5)),
        ("Strict enforcement + overlay",
         _clone(case,
                classes=_shift_overload_to_legal(case.classes, 0.1),
                capacity_m_esal=case.capacity_m_esal * 1.5)),
    ]
    rows = []
    base_life = None
    for name, variant in variants:
        result = analyse(variant)
        life = result["life_years_actual"]
        if base_life is None:
            base_life = life
        rows.append({
            "scenario": name,
            "damage_multiplier": result["damage_multiplier"],
            "life_years": life,
            "gain_years_vs_do_nothing": life - base_life,
            "remaining_life_years": result["remaining_life_years"],
        })
    return rows


# --------------------------------------------------------------------------
# Monte Carlo (seeded, reproducible)
# --------------------------------------------------------------------------
def _percentile(sorted_values: list, pct: float) -> float:
    if not sorted_values:
        raise ValueError("no values")
    if len(sorted_values) == 1:
        return sorted_values[0]
    rank = (pct / 100.0) * (len(sorted_values) - 1)
    low = int(math.floor(rank))
    high = min(low + 1, len(sorted_values) - 1)
    frac = rank - low
    return sorted_values[low] * (1.0 - frac) + sorted_values[high] * frac


def monte_carlo(case: PavementCase, samples: int = 5000,
                seed: int = 20261227) -> dict:
    """Seeded uncertainty propagation for pavement life.

    Uncertainties (screening assumptions, stated openly):
    - exponent: triangular 3.5-4.5, mode at the case exponent (clamped);
    - growth: triangular, +/-1.5 percentage points around the case value;
    - trucks/day: triangular multiplier 0.85-1.15, mode 1.0;
    - axle shares: lognormal jitter (sigma 0.35 on overloaded classes,
      0.15 on the legal class), renormalised; zero shares stay zero.
    Lives are capped at LIFE_CAP_YEARS when summarising percentiles.
    """
    case.validate()
    if samples < 100:
        raise ValueError("use at least 100 Monte Carlo samples")
    rng = random.Random(seed)
    mode_exp = min(4.5, max(3.5, case.exponent))
    lives = []
    below_design = 0
    for _ in range(samples):
        exponent = rng.triangular(3.5, 4.5, mode_exp)
        growth = rng.triangular(case.growth_pct_per_year - 1.5,
                                case.growth_pct_per_year + 1.5,
                                case.growth_pct_per_year)
        trucks = case.trucks_per_day * rng.triangular(0.85, 1.15, 1.0)
        jittered = []
        for i, c in enumerate(case.classes):
            sigma = 0.15 if i == 0 else 0.35
            share = c.share_pct * math.exp(rng.gauss(0.0, sigma)) \
                if c.share_pct > 0 else 0.0
            jittered.append(AxleClass(c.name, c.load_kn, share))
        mult = damage_multiplier(jittered, exponent)
        annual = annual_esal(trucks, case.legal_esal_per_truck, mult)
        life = life_to_capacity(case.capacity_m_esal * 1e6, annual,
                                growth / 100.0)
        if life < case.design_life_years:
            below_design += 1
        lives.append(min(life, LIFE_CAP_YEARS))
    lives.sort()
    return {
        "samples": samples,
        "seed": seed,
        "p_life_below_design": below_design / samples,
        "median_life_years": _percentile(lives, 50),
        "p10_life_years": _percentile(lives, 10),
        "p90_life_years": _percentile(lives, 90),
        "mean_life_years_capped": sum(lives) / len(lives),
    }


# --------------------------------------------------------------------------
# One-at-a-time sensitivity
# --------------------------------------------------------------------------
def sensitivity(case: PavementCase) -> list:
    """Life under +/- perturbations of each driver, ranked by swing."""
    case.validate()
    base_life = analyse(case)["life_years_actual"]

    def scaled_overload(factor: float) -> list:
        classes = [AxleClass(case.classes[0].name, case.classes[0].load_kn,
                             case.classes[0].share_pct)]
        classes += [AxleClass(c.name, c.load_kn, c.share_pct * factor)
                    for c in case.classes[1:]]
        return classes

    drivers = [
        ("Axle-load exponent (±0.5)",
         _clone(case, exponent=max(0.1, case.exponent - 0.5)),
         _clone(case, exponent=case.exponent + 0.5)),
        ("Traffic growth (±1 pp/yr)",
         _clone(case, growth_pct_per_year=case.growth_pct_per_year - 1.0),
         _clone(case, growth_pct_per_year=case.growth_pct_per_year + 1.0)),
        ("Trucks per day (±15%)",
         _clone(case, trucks_per_day=case.trucks_per_day * 0.85),
         _clone(case, trucks_per_day=case.trucks_per_day * 1.15)),
        ("Design capacity (±20%)",
         _clone(case, capacity_m_esal=case.capacity_m_esal * 0.8),
         _clone(case, capacity_m_esal=case.capacity_m_esal * 1.2)),
        ("Legal ESAL per truck (±15%)",
         _clone(case, legal_esal_per_truck=case.legal_esal_per_truck * 0.85),
         _clone(case, legal_esal_per_truck=case.legal_esal_per_truck * 1.15)),
        ("Overloaded share (×0.75 / ×1.25)",
         _clone(case, classes=scaled_overload(0.75)),
         _clone(case, classes=scaled_overload(1.25))),
    ]
    rows = []
    for name, low_case, high_case in drivers:
        life_low_input = analyse(low_case)["life_years_actual"]
        life_high_input = analyse(high_case)["life_years_actual"]
        rows.append({
            "driver": name,
            "base_life_years": base_life,
            "life_at_low_input": life_low_input,
            "life_at_high_input": life_high_input,
            "swing_years": abs(life_high_input - life_low_input),
        })
    rows.sort(key=lambda r: r["swing_years"], reverse=True)
    return rows


# --------------------------------------------------------------------------
# Synthetic segment portfolio (mirrors synthetic_segments.csv exactly)
# --------------------------------------------------------------------------
# SYNTHETIC data invented for demonstration. Segment A-J are not real
# highways and none of these numbers are measured statistics.
SYNTHETIC_SEGMENTS = [
    # name, capacity M ESAL, design life, trucks/day, ESAL/truck,
    # growth %/yr, years in service, shares legal/mild/moderate/severe %
    ("Segment A", 80.0, 20.0, 2200.0, 2.4, 4.5, 5.0, (60.0, 24.0, 11.0, 5.0)),
    ("Segment B", 60.0, 20.0, 3100.0, 2.8, 5.5, 6.0, (45.0, 28.0, 17.0, 10.0)),
    ("Segment C", 100.0, 20.0, 1800.0, 2.2, 3.5, 3.0, (72.0, 18.0, 7.0, 3.0)),
    ("Segment D", 45.0, 15.0, 2600.0, 2.6, 5.0, 8.0, (50.0, 26.0, 15.0, 9.0)),
    ("Segment E", 90.0, 20.0, 3400.0, 3.0, 6.0, 7.0, (40.0, 30.0, 19.0, 11.0)),
    ("Segment F", 70.0, 20.0, 1500.0, 2.1, 4.0, 12.0, (66.0, 20.0, 9.0, 5.0)),
    ("Segment G", 55.0, 15.0, 2000.0, 2.5, 4.8, 6.0, (58.0, 25.0, 12.0, 5.0)),
    ("Segment H", 120.0, 20.0, 4200.0, 3.1, 5.2, 4.0, (48.0, 27.0, 16.0, 9.0)),
    ("Segment I", 65.0, 20.0, 1200.0, 2.0, 3.0, 14.0, (78.0, 14.0, 6.0, 2.0)),
    ("Segment J", 50.0, 15.0, 2900.0, 2.7, 5.8, 5.0, (38.0, 31.0, 20.0, 11.0)),
]

SEGMENT_LOADS_KN = (80.0, 95.0, 110.0, 130.0)
SEGMENT_CLASS_NAMES = ("Legal", "Mild overload", "Moderate overload",
                       "Severe overload")


def segment_case(row: tuple) -> PavementCase:
    (name, capacity, design_life, trucks, esal, growth, elapsed,
     shares) = row
    classes = [AxleClass(n, load, share) for n, load, share in
               zip(SEGMENT_CLASS_NAMES, SEGMENT_LOADS_KN, shares)]
    return PavementCase(capacity_m_esal=capacity,
                        design_life_years=design_life,
                        trucks_per_day=trucks,
                        legal_esal_per_truck=esal,
                        growth_pct_per_year=growth,
                        years_in_service=elapsed,
                        classes=classes)


def rank_segments(segments: list = None) -> list:
    """Synthetic segments ranked by remaining life (shortest first)."""
    rows = []
    for row in (segments if segments is not None else SYNTHETIC_SEGMENTS):
        result = analyse(segment_case(row))
        rows.append({
            "segment": row[0],
            "damage_multiplier": result["damage_multiplier"],
            "life_years_actual": result["life_years_actual"],
            "remaining_life_years": result["remaining_life_years"],
            "capacity_consumed_pct": result["capacity_consumed_pct"],
        })
    rows.sort(key=lambda r: r["remaining_life_years"])
    return rows


# --------------------------------------------------------------------------
# Command line
# --------------------------------------------------------------------------
def _fmt(value: float, digits: int = 2) -> str:
    if math.isinf(value):
        return "inf"
    return f"{value:,.{digits}f}"


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Pavement life loss from overloaded axles (screening).")
    parser.add_argument("--json", action="store_true",
                        help="print the worked example as JSON")
    parser.add_argument("--segments", action="store_true",
                        help="print the synthetic segment ranking")
    parser.add_argument("--samples", type=int, default=5000,
                        help="Monte Carlo samples (default 5000)")
    parser.add_argument("--seed", type=int, default=20261227,
                        help="Monte Carlo seed (default 20261227)")
    args = parser.parse_args()

    if args.segments:
        print("Synthetic segments ranked by remaining life (shortest first)")
        print("SYNTHETIC data - not real highways or measured statistics.")
        for r in rank_segments():
            print(f"  {r['segment']}: remaining {_fmt(r['remaining_life_years'])} yr"
                  f" | life {_fmt(r['life_years_actual'])} yr"
                  f" | multiplier x{_fmt(r['damage_multiplier'])}"
                  f" | capacity consumed {_fmt(r['capacity_consumed_pct'], 1)}%")
        return

    case = worked_example_case()
    result = analyse(case)
    scen = scenarios(case)
    mc = monte_carlo(case, samples=args.samples, seed=args.seed)
    sens = sensitivity(case)

    if args.json:
        print(json.dumps({"case": "worked example (illustrative)",
                          "analysis": result, "scenarios": scen,
                          "monte_carlo": mc, "sensitivity": sens},
                         indent=2, default=str))
        return

    print("Worked example - illustrative screening case (not measured data)")
    print(f"  Capacity {_fmt(case.capacity_m_esal, 0)}M ESAL, design life "
          f"{_fmt(case.design_life_years, 0)} yr, {_fmt(case.trucks_per_day, 0)} "
          f"trucks/day, {_fmt(case.legal_esal_per_truck)} legal ESAL/truck, "
          f"growth {_fmt(case.growth_pct_per_year, 1)}%/yr, "
          f"{_fmt(case.years_in_service, 0)} yr in service")
    for c in result["classes"]:
        print(f"    {c['name']:<18} {_fmt(c['load_kn'], 0)} kN  "
              f"share {_fmt(c['share_pct_normalised'], 1)}%  "
              f"LEF {_fmt(c['lef'])}  damage {_fmt(c['damage_contribution_pct'], 1)}%")
    print(f"  Damage multiplier vs all-legal : x{_fmt(result['damage_multiplier'], 3)}")
    print(f"  Annual ESAL legal / actual     : "
          f"{_fmt(result['annual_esal_legal'] / 1e6)}M / "
          f"{_fmt(result['annual_esal_actual'] / 1e6)}M")
    print(f"  Pavement life all-legal        : {_fmt(result['life_years_all_legal'])} yr")
    print(f"  Pavement life actual mix       : {_fmt(result['life_years_actual'])} yr")
    print(f"  Life lost to overload          : {_fmt(result['life_lost_years'])} yr "
          f"({_fmt(result['life_lost_pct'], 1)}%)")
    print(f"  Capacity consumed after {_fmt(case.years_in_service, 0)} yr : "
          f"{_fmt(result['capacity_consumed_pct'], 1)}%")
    print(f"  Remaining life                 : {_fmt(result['remaining_life_years'])} yr")
    print("  Scenarios:")
    for s in scen:
        print(f"    {s['scenario']:<42} life {_fmt(s['life_years'])} yr "
              f"(gain {_fmt(s['gain_years_vs_do_nothing'])} yr)")
    print(f"  Monte Carlo ({mc['samples']} samples, seed {mc['seed']}): "
          f"P(life < design life) = {_fmt(100 * mc['p_life_below_design'], 1)}%, "
          f"median {_fmt(mc['median_life_years'])} yr, "
          f"P10 {_fmt(mc['p10_life_years'])} yr, P90 {_fmt(mc['p90_life_years'])} yr")
    print("  Sensitivity (ranked by life swing):")
    for s in sens:
        print(f"    {s['driver']:<34} life {_fmt(s['life_at_low_input'])}-"
              f"{_fmt(s['life_at_high_input'])} yr (swing {_fmt(s['swing_years'])} yr)")


if __name__ == "__main__":
    main()
