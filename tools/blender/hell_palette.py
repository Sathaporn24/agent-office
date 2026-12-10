"""Shared Blender material names and fallback colors for the Hell batches."""

import sys

sys.dont_write_bytecode = True
import ao_common as ao


HELL_PALETTE = {
    'H_basalt': ('#3A2E30', 0.9, 0),
    'H_basalt_dark': ('#231C1F', 0.92, 0),
    'H_obsidian': ('#141016', 0.25, 0.2),
    'H_cracked_stone': ('#3A2E30', 0.88, 0),
    'H_iron_rust': ('#3B302C', 0.6, 0.55),
    'H_copper': ('#B4633A', 0.4, 0.75),
    'H_gold_trim': ('#D4A437', 0.35, 0.8),
    'H_bone': ('#D8CCB4', 0.85, 0),
    'H_paper_old': ('#D9CDB0', 0.9, 0),
    'H_cloth_red': ('#7A1010', 0.95, 0),
    'H_gem': ('#FF3B1F', 0.2, 0),
}

# ao.mat() assigns emissive color to the entire surface. Stone emission is map-only.
HELL_EMISSIVE = {'H_gem'}


def register():
    ao.PALETTE.update(HELL_PALETTE)
    ao.EMISSIVE |= HELL_EMISSIVE
