"""Physical drive envelopes in seconds and rad/s, independent of hardware settings."""

from dataclasses import dataclass, field
from cmath import exp
from math import isfinite, pi


@dataclass(frozen=True)
class SquarePulse:
    start_s: float = field(metadata={"unit": "s"})
    duration_s: float = field(metadata={"unit": "s"})
    amplitude_rad_s: float = field(metadata={"unit": "rad/s"})
    phase_rad: float = field(default=0.0, metadata={"unit": "rad"})

    def __post_init__(self):
        if not all(isfinite(x) for x in (
            self.start_s, self.duration_s, self.amplitude_rad_s, self.phase_rad
        )):
            raise ValueError("Pulse parameters must be finite")
        if self.start_s < 0 or self.duration_s <= 0 or self.amplitude_rad_s < 0:
            raise ValueError("Pulse start/amplitude must be nonnegative and duration positive")

    def __call__(self, time_s: float) -> complex:
        if self.start_s <= time_s < self.start_s + self.duration_s:
            return self.amplitude_rad_s * exp(1j * self.phase_rad)
        return 0j


@dataclass(frozen=True)
class PulseSequence:
    """Ordered, non-overlapping pulses on one physical drive channel."""

    pulses: tuple[SquarePulse, ...]

    def __post_init__(self):
        object.__setattr__(self, "pulses", tuple(self.pulses))
        if not self.pulses or any(not isinstance(p, SquarePulse) for p in self.pulses):
            raise ValueError("Supply at least one SquarePulse")
        for previous, current in zip(self.pulses, self.pulses[1:]):
            if current.start_s < previous.start_s + previous.duration_s:
                raise ValueError("Pulses must be ordered and must not overlap")

    @property
    def duration_s(self) -> float:
        last = self.pulses[-1]
        return last.start_s + last.duration_s

    @property
    def max_step_s(self) -> float:
        return min(p.duration_s for p in self.pulses) / 20

    def __call__(self, time_s: float) -> complex:
        return sum((pulse(time_s) for pulse in self.pulses), 0j)

    @classmethod
    def ramsey(cls, omega_rad_s: float, dark_time_s: float, second_phase_rad: float = 0.0):
        if not isfinite(omega_rad_s) or omega_rad_s <= 0:
            raise ValueError("omega_rad_s must be finite and positive")
        if not isfinite(dark_time_s) or dark_time_s < 0:
            raise ValueError("dark_time_s must be finite and nonnegative")
        duration = pi / (2 * omega_rad_s)
        return cls((
            SquarePulse(0.0, duration, omega_rad_s),
            SquarePulse(duration + dark_time_s, duration, omega_rad_s, second_phase_rad),
        ))
