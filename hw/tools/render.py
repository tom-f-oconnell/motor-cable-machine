#!/usr/bin/env python3
"""Pictures of the finished board, one PNG per view, for reading without KiCad.

usage: render.py <board.kicad_pcb> <outdir>      (needs KICAD_CLI in the environment; see kienv.sh)
"""
import os
import subprocess
import sys

import cairosvg

VIEWS = {
    "top": "B.Cu,In2.Cu,F.Cu,F.SilkS,Edge.Cuts",       # everything, top copper and print in front
    "top_copper": "F.Cu,Edge.Cuts",
    "inner_ground": "In1.Cu,Edge.Cuts",
    "inner_power": "In2.Cu,Edge.Cuts",
    "bottom_copper": "B.Cu,Edge.Cuts",
    "silkscreen": "F.SilkS,F.Mask,Edge.Cuts",
}


def render(board, outdir, width=2000):
    os.makedirs(outdir, exist_ok=True)
    cli = os.environ.get("KICAD_CLI", "kicad-cli")
    made = []
    for name, layers in VIEWS.items():
        svg = os.path.join(outdir, name + ".svg")
        args = [cli, "pcb", "export", "svg", "--output", svg, "--layers", layers, "--exclude-drawing-sheet",
                "--page-size-mode", "2"]
        if name != "top":
            args.append("--black-and-white")
        subprocess.run(args + [board], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        png = os.path.join(outdir, "board_" + name + ".png")
        cairosvg.svg2png(url=svg, write_to=png, output_width=width, background_color="white")
        os.remove(svg)
        made.append(png)
    return made


if __name__ == "__main__":
    for path in render(sys.argv[1], sys.argv[2]):
        print(path)
