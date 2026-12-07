import numpy as np
import qutip as qt
from xscript.tools import plot_line, plot_show

# ==========================================
# 1. Parameters (hbar = 1)
# ==========================================

omega_0 = 2.0
omega_L = 2.0
Omega = 1.0
Gamma = 0.3
t_end = 20.0

delta = omega_0 - omega_L
tlist = np.linspace(0, t_end, 1000)

# ==========================================
# 2. Basis states and operators
# ==========================================

ket0 = qt.basis(2, 0)
ket1 = qt.basis(2, 1)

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

# Spontaneous emission: |1> -> |0>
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

# Resonant driving (delta = 0), underdamped regime
Omega_d = np.sqrt(np.abs(Omega)**2 - Gamma**2 / 16)

pop1_ss = np.abs(Omega)**2 / (Gamma**2 + 2 * np.abs(Omega)**2)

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
    x_label="Time (s)",
    y_label="Population",
    title="Two-Level System: Lindblad Dynamics",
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
    markevery=20,
    markersize=5,
    markerfacecolor="none",
    ax=ax,
)

plot_line(
    tlist, pop1_expm,
    label=r"$P_1$ Liouvillian exponential",
    linestyle="none",
    marker="s",
    markevery=20,
    markersize=5,
    markerfacecolor="none",
    ax=ax,
)

plot_show()