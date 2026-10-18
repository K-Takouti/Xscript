import numpy as np

from xscript.tools.tools_plot import * 



# -------------------------------------------------
# Test data
# -------------------------------------------------

x = np.linspace(0, 2 * np.pi, 200)

y_sin = np.sin(x)
y_cos = np.cos(x)

# -------------------------------------------------
# Line plot
# -------------------------------------------------

plot_line(
    x,
    y_sin,
    label="sin(x)",
    title="Line plot",
    x_label="x",
    y_label="y",
)

# # -------------------------------------------------
# # Scatter plot
# # -------------------------------------------------

plot_scatter(
    x[::10],
    y_sin[::10],
    label="samples",
    title="Scatter plot",
    x_label="x",
    y_label="y",
)

# -------------------------------------------------
# 2D plot
# -------------------------------------------------

x_2d = np.linspace(-2, 2, 100)
y_2d = np.linspace(-2, 2, 80)

plot_2d(
    x_2d,
    y_2d,
    lambda X, Y: np.exp(-(X**2 + Y**2)),
    title="2D Gaussian",
    x_label="x",
    y_label="y",
    colorbar_label="z",
    new_figure=True,
)

# -------------------------------------------------
# Grid example
# -------------------------------------------------

axes = plot_grid( 4, ncols=2)

# Line plot
plot_line(
    x,
    y_sin,
    ax=axes[0],
    title="Sine",
    x_label="x",
    y_label="y",
)

# Line plot with report
plot_line(
    x,
    y_cos,
    ax=axes[1],
    title="Cosine",
    x_label="x",
    y_label="y",
)

plot_report(
    ("mean", np.mean(y_cos)),
    ("maximum", np.max(y_cos)),
    ("minimum", np.min(y_cos)),
    ("std", np.std(y_cos)),
    ax=axes[1],
    # title="Statistics",
    loc = "lower left"

)

# Scatter plot
plot_scatter(
    x[::10],
    y_sin[::10],
    ax=axes[2],
    title="Sampled sine",
    x_label="x",
    y_label="y",
)

# Combined signal
plot_line(
    x,
    y_sin + y_cos,
    ax=axes[3],
    title="sin(x) + cos(x)",
    x_label="x",
    y_label="y",
)


# -------------------------------------------------
# Reference lines
# -------------------------------------------------

plot_line_vertical(
    np.pi,
    ax=axes[0],
    label="x = pi",
)

plot_line_horizontal(
    0.5,
    ax=axes[0],
    label="y = 0.5",
)



# -------------------------------------------------
# Larger grid example
# -------------------------------------------------

axes_7 = plot_grid(7)

for i in range(7):
    plot_line(
        x,
        np.sin(x + i * 0.3),
        ax=axes_7[i],
        title=f"Signal {i + 1}",
        x_label="x",
        y_label="y",
    )

# -------------------------------------------------
# Disable all previous plot
# -------------------------------------------------
plot_discard()


# -------------------------------------------------
# Disable all previous plot
# -------------------------------------------------

# -------------------------------------------------
# Show
# -------------------------------------------------

plot_show()