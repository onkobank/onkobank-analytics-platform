import html
from typing import Any


def render_svg(artifact: dict[str, Any], width: int = 800, height: int = 460) -> str:
    margin = 55
    groups = artifact.get("groups", [])
    max_time = (
            max((point["time"] for group in groups for point in group.get("curve", [])), default=1) or 1
    )
    colors = ["#1261a0", "#c23b22", "#2f7d32", "#7b4ab5"]
    parts = [
        f'<svg viewBox="0 0 {width} {height}" role="img" '
        'aria-label="Kaplan-Meier survival plot" xmlns="http://www.w3.org/2000/svg">',
        '<rect width="100%" height="100%" fill="white"/>',
        f'<path d="M {margin} {margin} V {height - margin} H {width - margin}" '
        'stroke="#333" fill="none"/>',
    ]
    for index, group in enumerate(groups):
        curve = group.get("curve", [])
        if not curve:
            continue
        coordinates: list[str] = []
        previous_y: float | None = None
        for point in curve:
            x = margin + point["time"] / max_time * (width - 2 * margin)
            y = margin + (1 - point["survival"]) * (height - 2 * margin)
            if previous_y is not None:
                coordinates.append(f"L {x:.2f} {previous_y:.2f}")
            coordinates.append(f"L {x:.2f} {y:.2f}")
            previous_y = y
        color = colors[index % len(colors)]
        path = " ".join(coordinates).replace("L", "M", 1)
        parts.append(f'<path d="{path}" stroke="{color}" fill="none" stroke-width="2"/>')
        parts.append(
            f'<text x="{width - margin - 150}" y="{margin + index * 22}" fill="{color}">'
            f"{html.escape(str(group['label']))} (n={group['patient_count']})</text>"
        )
    parts.extend(
        [
            f'<text x="{width / 2}" y="{height - 10}" text-anchor="middle">Time</text>',
            '<text x="15" y="230" transform="rotate(-90 15 230)" '
            'text-anchor="middle">Survival probability</text>',
            "</svg>",
        ]
    )
    return "".join(parts)
