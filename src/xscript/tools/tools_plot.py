import matplotlib.pyplot as plt
import numpy as np
from matplotlib.ticker import AutoLocator, AutoMinorLocator
import weakref


# -------------------------------------------------
# Default Parameters 
# -------------------------------------------------

FIG_SIZE = (18, 6)



# -------------------------------------------------
# Configuration Methodes
# -------------------------------------------------

class _FigureRegistry:
    def __init__(self):
        self._current_ax        = None
        self._grid_axes         = weakref.WeakSet()
        self._legend_settings   = weakref.WeakKeyDictionary()

    def set_current(self, ax):
        self._current_ax = weakref.ref(ax)

    def get_current(self):
        if self._current_ax is None:
            return None

        ax = self._current_ax()

        if ax is None:
            self._current_ax = None
            return None

        fig = ax.figure
        number = getattr(fig, "number", None)

        if (
            number is None
            or not plt.fignum_exists(number)
            or ax not in fig.axes
        ):
            self._current_ax = None
            return None

        return ax


    def mark_grid_axis(self, ax):
        self._grid_axes.add(ax)

    def is_grid_axis(self, ax):
        return ax in self._grid_axes

    def legend_settings(self, ax):
        return self._legend_settings.setdefault(
            ax,
            {"enabled": True, "loc": None},
        )

    def clear(self):
        self._current_ax = None
        self._grid_axes.clear()
        self._legend_settings.clear()


_FIGURES = _FigureRegistry()


def _get_axis(ax=None, *, new_figure=False, figsize=None):

    if ax is not None:
        _FIGURES.set_current(ax)
        return ax

    if not new_figure:
        ax = _FIGURES.get_current()

        if ax is not None:
            return ax

    _, ax = plt.subplots(
        figsize=figsize,
        layout="constrained",
    )

    _configure_locators(ax)
    _configure_grid(ax, grid_on=True)

    _FIGURES.set_current(ax)

    return ax


def _configure_grid(ax,*,grid_on=None,alpha=0.15,color="grey",):
    if grid_on is None:
        return
    if not grid_on:
        ax.grid(False, which="both")
        return
    
    ax.grid(True, which="major")
    ax.grid(True, which="minor", alpha=alpha, color=color)


def _configure_locators(ax):
        ax.xaxis.set_major_locator(AutoLocator())
        ax.xaxis.set_minor_locator(AutoMinorLocator())

        ax.yaxis.set_major_locator(AutoLocator())
        ax.yaxis.set_minor_locator(AutoMinorLocator())


def _configure_legend(ax, *, enabled=None, legend_loc=None):
    settings = _FIGURES.legend_settings(ax)

    if enabled is not None:
        settings["enabled"] = enabled

    if legend_loc is not None:
        settings["loc"] = legend_loc

    existing = ax.get_legend()
    handles, labels = ax.get_legend_handles_labels()

    if not settings["enabled"] or not labels:
        if existing is not None:
            existing.remove()
        return

    options = {
        "frameon": False,
        "fontsize": "small",
    }

    if settings["loc"] is not None:
        options["loc"] = settings["loc"]
    elif _FIGURES.is_grid_axis(ax):
        options["loc"] = "best"
    else:
        options.update(
            loc="upper left",
            bbox_to_anchor=(1.02, 1.0),
            borderaxespad=0.0,
        )

    ax.legend(handles, labels, **options)


def _configure_axis(
    ax,
    *,
    title=None,
    x_label=None,
    y_label=None,
    x_lim=None,
    y_lim=None,
    grid=None,
):
    if x_label is not None:
        ax.set_xlabel(x_label)

    if y_label is not None:
        ax.set_ylabel(y_label)

    if x_lim is not None:
        ax.set_xlim(x_lim)

    if y_lim is not None:
        ax.set_ylim(y_lim)

    if title is not None:
        ax.set_title(title)

    _configure_grid(ax, grid_on=grid)


# -------------------------------------------------
# Reports / Save / Show
# -------------------------------------------------

def _format_report_value(value, precision=3):
    if isinstance(value, (float, np.floating)):
        number_format = f".{precision}g"
        return format(value, number_format)

    return str(value)


def _report_text(entries, title=None, precision=3):
    lines = [
        f"{name}: {_format_report_value(value, precision)}"
        for name, value in entries
    ]

    if title is not None:
        lines.insert(0, str(title))
    return "\n".join(lines)



def plot_report(
    *entries,
    ax=None,
    title=None,
    loc="upper right",
    fontsize=8,
    max_entries=6,
    precision=3
):
    """Add a small report box inside a plot.

    Intended for short summaries only.

    precision mean number of significant digits
    """

    if not entries:
        raise ValueError("Provide at least one report entry.")

    if len(entries) > max_entries:
        raise ValueError(f"plot_report supports at most {max_entries} entries.")

    locations = {
        "upper left":  (0.02, 0.98, "left",  "top"),
        "upper right": (0.98, 0.98, "right", "top"),
        "lower left":  (0.02, 0.02, "left",  "bottom"),
        "lower right": (0.98, 0.02, "right", "bottom"),
    }

    if loc not in locations:
        raise ValueError(
            f"loc must be one of {tuple(locations)}"
        )

    ax = _get_axis(ax)

    x, y, ha, va = locations[loc]

    text = _report_text(
        entries,
        title=title,
        precision=precision
    )

    ax.text(
        x,
        y,
        text,
        transform=ax.transAxes,
        horizontalalignment=ha,
        verticalalignment=va,
        fontsize=fontsize,
        bbox={
            "boxstyle": "round,pad=0.4",
            "facecolor": "white",
            "alpha": 0.85,
        },
    )

    return ax


def plot_save(
    path,
    *,
    ax=None,
    dpi=200,
    transparent=False,
):
    """Save the entire figure containing ax, or the current Xscript figure."""

    if ax is None:
        ax = _FIGURES.get_current()

    if ax is None:
        raise RuntimeError("No current figure available to save.")

    ax.figure.savefig(
        path,
        dpi=dpi,
        transparent=transparent,
    )


def plot_discard():
    """Discard all figures created so far."""
    plt.close("all")
    _FIGURES.clear()


def plot_show(block = True):
    plt.show(block = block)


# -------------------------------------------------
# Plotting
# -------------------------------------------------

def plot_line(
    x,
    y,
    *,
    label=None,
    ax=None,
    title=None,
    x_label=None,
    y_label=None,
    x_lim=None,
    y_lim=None,
    new_figure=True,
    figsize= FIG_SIZE ,
    grid=None,
    legend_on=None,
    legend_loc=None,
    **kwargs,
):
    ax = _get_axis(
        ax,
        new_figure=new_figure,
        figsize=figsize,
    )

    ax.plot(x, y, label=label, **kwargs)

    _configure_axis(
        ax,
        title=title,
        x_label=x_label,
        y_label=y_label,
        x_lim=x_lim,
        y_lim=y_lim,
        grid=grid,
    )



    _configure_legend(ax,enabled=legend_on,legend_loc=legend_loc)

    return ax


def plot_grid(
    n_plots,
    *,
    ncols=None,
    figsize_per_plot=(7, 4.5),
):
    """Create a readable grid of Matplotlib axes.

    By default, at most two columns are used to keep scientific
    plots large enough to inspect comfortably.

    Returns
    -------
    axes
        Flat array of axes. Unused axes are hidden.
    """

    if n_plots <= 0:
        raise ValueError("n_plots must be positive")

    if ncols is None:
        ncols = 1 if n_plots == 1 else 2

    if ncols <= 0:
        raise ValueError("ncols must be positive")

    nrows = int(np.ceil(n_plots / ncols))

    fig, axes = plt.subplots(
        nrows,
        ncols,
        figsize=(
            figsize_per_plot[0] * ncols,
            figsize_per_plot[1] * nrows,
        ),
        squeeze=False,
        layout="constrained",
    )

    axes = axes.flatten()

    for ax in axes[:n_plots]:
        _FIGURES.mark_grid_axis(ax)

        _configure_locators(ax)
        _configure_grid(ax, grid_on=True)

    # Hide unused subplot slots.
    for ax in axes[n_plots:]:
        ax.set_visible(False)

    _FIGURES.set_current(axes[0])
    return axes[:n_plots]


def plot_scatter(
    x,
    y,
    *,
    label=None,
    ax=None,
    title=None,
    x_label=None,
    y_label=None,
    x_lim=None,
    y_lim=None,
    new_figure=True,
    figsize=FIG_SIZE,
    grid=None,
    legend_on=None,
    legend_loc=None,
    **kwargs,
):
    ax = _get_axis(
        ax,
        new_figure=new_figure,
        figsize=figsize,
    )

    ax.scatter(x, y, label=label, **kwargs)

    _configure_axis(
        ax,
        title=title,
        x_label=x_label,
        y_label=y_label,
        x_lim=x_lim,
        y_lim=y_lim,
        grid=grid,
    )

    _configure_legend(ax,enabled=legend_on,legend_loc=legend_loc)

    return ax


def plot_2d(
    x,
    y,
    z,
    *,
    ax=None,
    title=None,
    x_label=None,
    y_label=None,
    colorbar=True,
    colorbar_label=None,
    new_figure=True,
    figsize=FIG_SIZE,
    **kwargs,
):
    ax = _get_axis(
        ax,
        new_figure=new_figure,
        figsize=figsize,
    )

    x = np.asarray(x)
    y = np.asarray(y)

    X, Y = np.meshgrid(x, y)
    Z = np.asarray(z(X, Y) if callable(z) else z)

    expected_shape = (len(y), len(x))

    if Z.shape != expected_shape:
        raise ValueError(
            f"z must have shape {expected_shape}, got {Z.shape}"
        )

    kwargs.setdefault("shading", "auto")
    mesh = ax.pcolormesh(X, Y, Z, **kwargs)

    _configure_axis(
        ax,
        title=title,
        x_label=x_label,
        y_label=y_label,
        grid=False,
    )

    if colorbar:
        bar = ax.figure.colorbar(mesh, ax=ax)

        if colorbar_label is not None:
            bar.set_label(colorbar_label)

    return ax


def plot_line_vertical(
    x,
    *,
    label=None,
    ax=None,
    new_figure=False,
    figsize=FIG_SIZE,
    legend_on=None,
    legend_loc=None,
    **kwargs,
):
    ax = _get_axis(
        ax,
        new_figure=new_figure,
        figsize=figsize,
    )

    # Select the next color based on existing lines.
    kwargs.setdefault("color", f"C{len(ax.lines) % 10}")

    ax.axvline(x=x, label=label, **kwargs)

    _configure_legend(ax,enabled=legend_on,legend_loc=legend_loc)

    return ax


def plot_line_horizontal(
    y,
    *,
    label=None,
    ax=None,
    new_figure=False,
    figsize=FIG_SIZE,
    legend_on=None,
    legend_loc=None,
    **kwargs,
):
    ax = _get_axis( ax, new_figure=new_figure, figsize=figsize,)

    kwargs.setdefault("color", f"C{len(ax.lines) % 10}")

    ax.axhline(y=y, label=label, **kwargs)

    _configure_legend(ax,enabled=legend_on,legend_loc=legend_loc)

    return ax




# -----------------------------------------

__all__ = [
    "plot_line",
    "plot_grid",
    "plot_line_vertical",
    "plot_line_horizontal",
    "plot_scatter",
    "plot_2d",
    "plot_save",
    "plot_report",
    "plot_show",
    "plot_discard",
]



# -------------------------------------------------
# Testing
# -------------------------------------------------
if __name__ == "__main__":

    # -------------------------------------------------
    # Test data
    # -------------------------------------------------

    x = np.linspace(0, 2 * np.pi, 200)

    y_sin = np.sin(x)
    y_cos = np.cos(x)

    # -------------------------------------------------
    # Line plot
    # -------------------------------------------------

    # plot_line(
    #     x,
    #     y_sin,
    #     label="sin(x)",
    #     title="Line plot",
    #     x_label="x",
    #     y_label="y",
    # )

    # # -------------------------------------------------
    # # Scatter plot
    # # -------------------------------------------------

    # plot_scatter(
    #     x[::10],
    #     y_sin[::10],
    #     label="samples",
    #     title="Scatter plot",
    #     x_label="x",
    #     y_label="y",
    # )

    # -------------------------------------------------
    # 2D plot
    # -------------------------------------------------

    # x_2d = np.linspace(-2, 2, 100)
    # y_2d = np.linspace(-2, 2, 80)

    # plot_2d(
    #     x_2d,
    #     y_2d,
    #     lambda X, Y: np.exp(-(X**2 + Y**2)),
    #     title="2D Gaussian",
    #     x_label="x",
    #     y_label="y",
    #     colorbar_label="z",
    #     new_figure=True,
    # )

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
    # Show
    # -------------------------------------------------

    plot_show()