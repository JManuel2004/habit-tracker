"""Gráficas SVG generadas en el servidor (sin dependencias)."""
from math import cos, pi, sin

from . import game


def radar(values, size=260, padding=40):
    c = size / 2
    r = c - padding
    n = len(game.ATTRS)

    def point(i, frac):
        ang = -pi / 2 + i * 2 * pi / n
        return c + r * frac * cos(ang), c + r * frac * sin(ang)

    def poly(frac_fn):
        return " ".join(f"{x:.1f},{y:.1f}" for x, y in (point(i, frac_fn(i)) for i in range(n)))

    span = game.MAX_VALUE - game.FLOOR_VALUE
    fracs = [max(0.02, (values[a] - game.FLOOR_VALUE) / span) for a in game.ATTRS]
    labels = []
    for i, a in enumerate(game.ATTRS):
        x, y = point(i, 1.22)
        anchor = "middle" if abs(x - c) < 8 else ("start" if x > c else "end")
        labels.append({"x": round(x, 1), "y": round(y + 4, 1), "anchor": anchor, "short": game.ATTR_SHORT[a], "value": int(values[a])})
    return {
        "size": size,
        "rings": [poly(lambda i, f=f: f) for f in (0.25, 0.5, 0.75, 1.0)],
        "axes": [{"x": round(point(i, 1)[0], 1), "y": round(point(i, 1)[1], 1)} for i in range(n)],
        "shape": poly(lambda i: fracs[i]),
        "dots": [{"x": round(point(i, fracs[i])[0], 1), "y": round(point(i, fracs[i])[1], 1)} for i in range(n)],
        "labels": labels,
        "c": c,
    }


def line_chart(points, width=640, height=200, pad=28):
    """points: lista de (fecha, valor)."""
    if len(points) < 2:
        return None
    vals = [v for _, v in points]
    lo, hi = min(vals), max(vals)
    if hi - lo < 4:
        mid = (hi + lo) / 2
        lo, hi = mid - 2, mid + 2
    lo, hi = lo - 1, hi + 1
    n = len(points)
    xs = [pad + i * (width - 2 * pad) / (n - 1) for i in range(n)]
    ys = [height - pad - (v - lo) / (hi - lo) * (height - 2 * pad) for v in vals]
    line = " ".join(f"{x:.1f},{y:.1f}" for x, y in zip(xs, ys))
    area = f"M{xs[0]:.1f},{height - pad} L" + " L".join(f"{x:.1f},{y:.1f}" for x, y in zip(xs, ys)) + f" L{xs[-1]:.1f},{height - pad} Z"
    ticks = []
    for k in range(3):
        v = lo + (hi - lo) * k / 2
        ticks.append({"y": round(height - pad - (v - lo) / (hi - lo) * (height - 2 * pad), 1), "label": f"{v:.0f}"})
    return {
        "width": width, "height": height, "line": line, "area": area, "ticks": ticks,
        "last": {"x": round(xs[-1], 1), "y": round(ys[-1], 1), "value": f"{vals[-1]:.1f}".replace(".", ",")},
        "first_date": points[0][0], "last_date": points[-1][0], "pad": pad,
        "delta": vals[-1] - vals[0],
    }
