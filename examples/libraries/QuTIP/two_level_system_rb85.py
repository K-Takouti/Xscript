import numpy as np
import qutip as qt
from xscript.physics.atoms import RB85
from xscript.tools import plot_line, plot_show

# --- TODO 

# To go beyond this approximation, We need to include:
# - Hyperfine and Zeeman sublevels.
# - Coupling to other atomic transitions.
# - Magnetic fields and polarization effects.
# - Doppler broadening from atomic motion.


# ==========================================
# 1. Physical parameters (hbar = 1)
# ==========================================

atom = RB85()

# Rb85 D2 cycling transition:
# |5S1/2, F=3, mF=3> -> |5P3/2, F'=4, mF'=4>
# Driven by sigma+ polarized light.

Gamma = 2 * np.pi * atom.D2.linewidth_hz * 1e-6  # 1/us

I_sat = 1.66932       # mW/cm^2
I_laser = 20.0        # mW/cm^2

# Rabi frequency from laser intensity
Omega = Gamma * np.sqrt(I_laser / (2 * I_sat))

# Resonant driving
delta = 0       # rad/us

# Time in microseconds
t_end = 0.5
tlist = np.linspace(0, t_end, 1000)

# ==========================================
# 2. Basis states and operators
# ==========================================

ket0 = qt.basis(2, 0)  # Ground state
ket1 = qt.basis(2, 1)  # Excited state

P0 = ket0.proj()
P1 = ket1.proj()

sz = P0 - P1
sp = ket1 * ket0.dag()
sm = sp.dag()

# ==========================================
# 3. RWA Hamiltonian and initial state
# ==========================================

H = -delta / 2 * sz - (Omega * sp + np.conj(Omega) * sm) / 2

psi0 = ket0
rho0 = psi0.proj()

# Spontaneous emission
c_ops = [np.sqrt(Gamma) * sm]

# ==========================================
# 4. Numerical solution (Lindblad solver)
# ==========================================

result = qt.mesolve(
    H, rho0, tlist,
    c_ops=c_ops,
    e_ops=[P0, P1],
)

pop0_numerical, pop1_numerical = result.expect

# ==========================================
# 5. Exact propagator (Liouvillian exponential)
# ==========================================

L = qt.liouvillian(H, c_ops)
rho0_vec = qt.operator_to_vector(rho0)

pop0_expm = np.empty_like(tlist)
pop1_expm = np.empty_like(tlist)

for i, t in enumerate(tlist):
    U = (L * t).expm()
    rho_t = qt.vector_to_operator(U * rho0_vec)

    pop0_expm[i] = qt.expect(P0, rho_t)
    pop1_expm[i] = qt.expect(P1, rho_t)

# ==========================================
# 6. Analytical solution (optical Bloch equations)
# ==========================================

# Resonant, underdamped regime: Omega > Gamma/4
Omega_d = np.sqrt(Omega**2 - Gamma**2 / 16)

pop1_ss = Omega**2 / (Gamma**2 + 2 * Omega**2)

pop1_analytical = pop1_ss * (
    1 - np.exp(-3 * Gamma * tlist / 4) * (
        np.cos(Omega_d * tlist)
        + 3 * Gamma / (4 * Omega_d) * np.sin(Omega_d * tlist)
    )
)

pop0_analytical = 1 - pop1_analytical

# ==========================================
# 7. Plot all three solutions
# ==========================================

# Numerical: solid lines
ax = plot_line(
    tlist, pop0_numerical,
    label=r"$P_0$ numerical",
    linestyle="-",
    x_label="Time (µs)",
    y_label="Population",
    title="Rb85 D2 Cycling Transition: Rabi Oscillations",
    grid=True,
)

plot_line(
    tlist, pop1_numerical,
    label=r"$P_1$ numerical",
    linestyle="-",
    ax=ax,
)

# Analytical: dashed lines
plot_line(
    tlist, pop0_analytical,
    label=r"$P_0$ analytical",
    linestyle="--",
    ax=ax,
)

plot_line(
    tlist, pop1_analytical,
    label=r"$P_1$ analytical",
    linestyle="--",
    ax=ax,
)

# Liouvillian exponential: markers
plot_line(
    tlist, pop0_expm,
    label=r"$P_0$ Liouvillian exponential",
    linestyle="none",
    marker="o",
    markevery=50,
    markersize=5,
    markerfacecolor="none",
    ax=ax,
)

plot_line(
    tlist, pop1_expm,
    label=r"$P_1$ Liouvillian exponential",
    linestyle="none",
    marker="s",
    markevery=50,
    markersize=5,
    markerfacecolor="none",
    ax=ax,
)

plot_show()