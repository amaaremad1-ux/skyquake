"""Meteor Impact & Multi-Physics Simulation Center.

Reduced-order but numerically explicit models for atmospheric entry, airburst
energy deposition, infrasound and seismic propagation, virtual station
observations, independent localization, and event classification.

Every output is a labeled synthetic simulation. Nothing in this package is an
observed measurement or an operational forecast.
"""

from __future__ import annotations

MODEL_VERSION = "meteor-center-1.0"
PROVENANCE_LABEL = "SYNTHETIC_SIMULATION"

__all__ = ["MODEL_VERSION", "PROVENANCE_LABEL"]
