"""Explicit supported model recipes for portable experiment stages."""
from dataclasses import replace
from math import isfinite
from numbers import Real

from xscript.physics.models import TwoLevelSystem, two_level_qutip
from xscript.physics.models.matrix import MatrixHamiltonian, matrix_qutip


def _resolve_drive(inputs, options, start_time_s, duration_s):
    """Pulse descriptors use stage-local starts; native drives use absolute time."""
    drive = inputs.get("rabi_rad_s")
    if not isinstance(drive, dict):
        return inputs
    if start_time_s < 0:
        raise ValueError("Portable pulse stages require a nonnegative absolute time origin")
    from .pulses.envelopes import PulseSequence, SquarePulse
    if set(drive) != {"pulses"}:
        raise ValueError("A drive descriptor requires a pulses list")
    pulses = [SquarePulse(**item) for item in drive["pulses"]]
    if any(p.start_s + p.duration_s > duration_s for p in pulses):
        raise ValueError("A local pulse extends beyond its stage")
    sequence = PulseSequence(tuple(replace(p, start_s=p.start_s + start_time_s) for p in pulses))
    bound = min(p.duration_s for p in pulses) / 20
    requested = options.get("max_step", 0)
    if isinstance(requested, bool) or not isinstance(requested, Real) or not isfinite(requested) or requested < 0:
        raise ValueError("max_step must be a finite nonnegative number")
    options["max_step"] = min(bound, requested) if requested else bound
    return {**inputs, "rabi_rad_s": sequence}


def build_stage_model(stage, resolved, start_time_s):
    data = stage.to_dict()
    inputs = dict(data["inputs"])
    options = dict(data["solver_options"])
    if data["model"] == "laser_driven_atom":
        from xscript.physics.atoms import RB85, RB87, AtomicTransition
        from xscript.physics.devices import DeviceLaserGaussian
        from xscript.physics.models import OpticalAttenuation
        from .laser_driven_atom import LaserDrivenAtom
        if set(resolved) != {"atom", "transition", "laser", "attenuation"}:
            raise ValueError("laser_driven_atom requires atom, transition, laser, attenuation resources")
        atom_data = dict(resolved["atom"])
        species = atom_data.pop("species")
        if species not in {"Rb85", "Rb87"}:
            raise ValueError("Supported species: Rb85, Rb87")
        atom = {"Rb85": RB85, "Rb87": RB87}[species](**atom_data)
        transition = dict(resolved["transition"])
        transition["initial"] = atom.level(**transition["initial"])
        transition["final"] = atom.level(**transition["final"])
        physical = LaserDrivenAtom(
            atom, AtomicTransition(**transition), DeviceLaserGaussian(**resolved["laser"]),
            OpticalAttenuation(**resolved["attenuation"]),
        ).build_model()
        if set(inputs) - {"rabi_rad_s", "detuning_rad_s", "decay_rate_s", "dephasing_rate_s"}:
            raise ValueError("Unsupported two-level controls")
        physical = replace(physical, **_resolve_drive(inputs, options, start_time_s, data["duration_s"]))
    else:
        if set(resolved) - {"model"}:
            raise ValueError("This model accepts only a 'model' parameter resource")
        inputs = {**resolved.get("model", {}), **inputs}
        if data["model"] == "matrix":
            physical = MatrixHamiltonian(dimensions=stage.representation.dimensions, **inputs)
            return physical, physical.adapt(matrix_qutip), options
        physical = TwoLevelSystem(**_resolve_drive(inputs, options, start_time_s, data["duration_s"]))
    if stage.representation.dimensions != (2,) or stage.representation.basis != (("g", "e"),):
        raise ValueError("Two-level recipes require one subsystem with ordered basis ('g', 'e')")
    return physical, physical.adapt(two_level_qutip), options
