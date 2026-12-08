"""Numerical accuracy and active-particle semantics of the classical integrators."""

import numpy as np
import pytest

from xscript.runtime.simulations import VerletConfig, VerletModel, verlet_quantity, verlet_run_sim


@pytest.mark.parametrize("method,gamma", [("velocity_verlet", 0.0), ("midpoint", 0.2)])
def test_second_order_convergence(method, gamma):
    errors = []
    for steps in (100, 200, 400):
        result = verlet_run_sim(
            VerletConfig(steps, num_points=1, dt=2/steps, method=method),
            VerletModel(accelerations=[lambda state, t: -state.positions-gamma*state.velocities]),
            position_fn=lambda i: 1.0, velocity_fn=lambda i: 0.0, record=(),
        )
        omega = np.sqrt(1-(gamma/2)**2)
        expected = np.exp(-gamma)*(np.cos(2*omega)+gamma/(2*omega)*np.sin(2*omega))
        errors.append(abs(result.final_positions[0, 0]-expected))
    assert 3.8 < errors[0]/errors[1] < 4.2
    assert 3.8 < errors[1]/errors[2] < 4.2


def test_verlet_energy_error_stays_bounded_over_many_periods():
    result = verlet_run_sim(
        VerletConfig(12000, num_points=1, dt=0.01, save_every=100),
        VerletModel(accelerations=[lambda state, t: -state.positions]),
        position_fn=lambda i: 1.0, velocity_fn=lambda i: 0.0, record=(),
        quantities=[verlet_quantity("energy", lambda state, t:
                    0.5*(state.positions**2 + state.velocities**2))],
    )
    assert np.max(np.abs(result.quantity_history["energy"] - 0.5)) < 1.3e-5


@pytest.mark.parametrize("method", ["velocity_verlet", "midpoint"])
def test_escaped_particles_are_excluded_and_remaining_motion_matches_single_particle(method):
    sizes = []

    def force(state, t):
        sizes.append(len(state.active))
        assert state.active.all()
        return -state.positions

    def escape(state, t):
        if t >= 0.2 and state.active[0]:
            state.deactivate(np.array([True, False]))
            return True
        return False

    config = VerletConfig(100, num_points=2, dt=0.01, save_every=1, method=method)
    pair = verlet_run_sim(config, VerletModel(accelerations=[force]),
                          position_fn=lambda i: i+1.0, velocity_fn=lambda i: 0.0,
                          actions=[escape])
    single = verlet_run_sim(VerletConfig(100, num_points=1, dt=0.01, method=method),
                            VerletModel(accelerations=[lambda state, t: -state.positions]),
                            position_fn=lambda i: 2.0, velocity_fn=lambda i: 0.0)
    assert set(sizes) == {1, 2}
    np.testing.assert_allclose(pair.final_positions[1], single.final_positions[0], atol=1e-14)
    np.testing.assert_allclose(pair.hist_position[20:, 0], pair.hist_position[20, 0][None, :]
                               + np.zeros_like(pair.hist_position[20:, 0]), atol=0)
    assert pair.final_state.accelerations[0, 0] == 0


def test_force_callbacks_cannot_mutate_the_run_state():
    def mutates(state, t):
        state.positions[:] = 0
        return 0

    with pytest.raises(ValueError, match="read-only"):
        verlet_run_sim(VerletConfig(1, num_points=1, dt=0.1),
                       VerletModel(accelerations=[mutates]),
                       position_fn=lambda i: 1.0, velocity_fn=lambda i: 0.0)


def test_integer_numpy_configuration_and_broadcast_forces():
    result = verlet_run_sim(
        VerletConfig(np.int64(10), num_points=np.int64(3), dt=0.1, save_every=np.int64(2)),
        VerletModel(accelerations=[lambda state, t: 1.0, lambda state, t: np.array([1., 2.])]),
        position_fn=lambda i: [0., 0.], velocity_fn=lambda i: [0., 0.],
    )
    np.testing.assert_allclose(result.final_positions, [[1., 1.5]]*3, atol=1e-14)
    np.testing.assert_array_equal(result.step_history, [0, 2, 4, 6, 8, 10])
