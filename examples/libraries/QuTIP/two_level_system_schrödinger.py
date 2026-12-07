import numpy as np
import qutip as qt
from xscript.tools import plot_line, plot_show

# ==========================================
# 1. Parameters (hbar = 1)
# ==========================================

omega_0 = 2.0
omega_L = 1.5
Omega = 1.0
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

# ==========================================
# 4. Numerical solution (Schrodinger solver)
# ==========================================

result = qt.sesolve(H, psi0, tlist, e_ops=[P0, P1])
pop0_numerical, pop1_numerical = result.expect

# ==========================================
# 5. Exact propagator (matrix exponential)
# ==========================================

pop0_expm = np.empty_like(tlist)
pop1_expm = np.empty_like(tlist)

for i, t in enumerate(tlist):
    U = (-1j * H * t).expm()
    psi_t = U * psi0

    pop0_expm[i] = qt.expect(P0, psi_t)
    pop1_expm[i] = qt.expect(P1, psi_t)

# ==========================================
# 6. Analytical solution (closed-form Rabi)
# ==========================================

Omega_R = np.sqrt(delta**2 + np.abs(Omega)**2)

if Omega_R == 0:
    pop1_analytical = np.zeros_like(tlist)
else:
    pop1_analytical = (
        np.abs(Omega)**2 / Omega_R**2
        * np.sin(Omega_R * tlist / 2)**2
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
    title="Rabi Oscillations: Comparison of Three Methods",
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

# Matrix exponential: markers
plot_line(
    tlist, pop0_expm,
    label=r"$P_0$ matrix exponential",
    linestyle="none",
    marker="o",
    markevery=10,
    markersize=5,
    markerfacecolor="none",
    ax=ax,
)

plot_line(
    tlist, pop1_expm,
    label=r"$P_1$ matrix exponential",
    linestyle="none",
    marker="s",
    markevery=10,
    markersize=5,
    markerfacecolor="none",
    ax=ax,
)

plot_show()