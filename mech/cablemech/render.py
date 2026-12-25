"""Preview pictures: the shared renderer (cad-render) and this project's colours."""

from cad_render import Extent, Mesh, Shot, contact_sheet, draw_callouts, extent_of, mesh_of, render, save, tessellate  # noqa: F401

PALETTE = {
    "drum": (0.86, 0.87, 0.90),
    "plate": (0.36, 0.42, 0.52),
    "foot": (0.50, 0.55, 0.62),
    "motor": (0.20, 0.21, 0.24),
    "axle": (0.62, 0.63, 0.66),
    "adapter": (0.78, 0.62, 0.30),
    "screw": (0.72, 0.73, 0.76),
    "cord": (0.16, 0.42, 0.82),
    "print": (0.95, 0.55, 0.18),
    "wood": (0.80, 0.66, 0.46),
    "rack": (0.72, 0.20, 0.18),
    # electronics enclosure
    "alu": (0.80, 0.82, 0.85),
    "supply": (0.66, 0.68, 0.71),
    "controller": (0.17, 0.17, 0.19),
    "pad": (0.55, 0.60, 0.70),
    "resistor": (0.80, 0.63, 0.24),
    "board": (0.16, 0.45, 0.27),
    "connector": (0.86, 0.86, 0.80),
    "cable": (0.25, 0.25, 0.27),
    "wire_red": (0.80, 0.14, 0.12),
    "wire_black": (0.10, 0.10, 0.11),
    "wire_blue": (0.16, 0.36, 0.75),
    "mains": (0.55, 0.52, 0.46),
}


def meshes(parts, tolerance: float = 0.15, angular: float = 0.4, skip=()):
    """Meshes of placed parts in their colours, coarse enough for a picture."""
    return [mesh_of(q.shape, PALETTE[q.color], tolerance, angular) for q in parts if q.name not in skip]
