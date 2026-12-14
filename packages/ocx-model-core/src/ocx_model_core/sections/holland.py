"""Holland (HP) bulb-flat catalogue knowledge, UNE-EN 10067:1997.

Shared by the IR section contours and the ``hp-bulb-flat`` upgrade filler.
The bulb angle is 30°; the outer radius r follows from the height b, the
bulb overhang c (bulb width minus web thickness) and the web thickness t by
the quadratic response surface fitted in
``docs/superpowers/Holland_profiles_with_r_estimator.xlsx`` (sheet
"r Estimator", 54 catalogue profiles: R² 0.99963, RMSE 0.094 mm,
max |residual| 0.306 mm). The estimate is an engineering approximation,
not a catalogue value.
"""
from __future__ import annotations

ANGLE_DEG = 30.0

# r [mm] = I + b·B + c·C + t·T + b²·BB + c²·CC + t²·TT + bc·BC + bt·BT + ct·CT
_I = -0.15272999280553445
_B, _C, _T = -0.011774794892696843, 0.3910630391856966, -0.009493608918706665
_BB, _CC, _TT = -0.0020790543534541977, -0.0791210926710602, -0.007021158539162279
_BC, _BT, _CT = 0.025749480435316455, 0.0050090281828079316, -0.030695450266620287

# HP catalogue (b, c) in mm, UNE-EN 10067:1997.
CATALOGUE_C: tuple[tuple[float, float], ...] = (
    (80, 14.0), (100, 15.5), (120, 17.0), (140, 19.0), (160, 22.0), (180, 25.0),
    (200, 28.0), (220, 31.0), (240, 34.0), (260, 37.0), (280, 40.0), (300, 43.0),
    (320, 46.0), (340, 49.0), (370, 53.5), (400, 58.0), (430, 62.5))

RANGE = {"b": (80.0, 430.0), "c": (14.0, 62.5), "t": (5.0, 20.0)}
RANGE_TEXT = "b 80-430, c 14-62.5, t 5-20 mm"


def estimate_radius_mm(b: float, c: float, t: float) -> float:
    """Estimated HP bulb outer radius r [mm] from b, c, t [mm]."""
    return (_I + _B * b + _C * c + _T * t + _BB * b * b + _CC * c * c + _TT * t * t
            + _BC * b * c + _BT * b * t + _CT * c * t)


def catalogue_c(b: float) -> float:
    """Catalogue bulb overhang c of the HP size with the nearest height (ties → smaller b)."""
    return min(CATALOGUE_C, key=lambda e: (abs(e[0] - b), e[0]))[1]


def outside_range(b: float, c: float, t: float) -> list[str]:
    """``"name=value"`` for each input [mm] outside the fitted estimator range."""
    inputs = {"b": b, "c": c, "t": t}
    return [f"{k}={v:.4g}" for k, v in inputs.items()
            if not RANGE[k][0] <= v <= RANGE[k][1]]
