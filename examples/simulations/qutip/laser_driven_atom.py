"""Build a physical two-level model from an atom, laser and optical attenuation."""

from xscript.physics.experiments import default_laser_experiment, run_laser_experiment
from xscript.simulations import QutipConfig


def run_example():
    result = run_laser_experiment(
        default_laser_experiment(),
        QutipConfig(num_steps=1000, dt_s=1e-9, save_every=5),
    )
    provenance = result.metadata["provenance"]
    for name, parameter in provenance["parameters"].items():
        print(f"{name}: {parameter['value']} {parameter['unit']} ({parameter['source']})")
    print(f"Final excited population: {result.quantity_history['population_e'][-1]:.6g}")
    return result


if __name__ == "__main__":
    run_example()
