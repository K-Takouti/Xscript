import matplotlib.pyplot as plt
import numpy as np


def _get_axis(ax=None, *, new_figure=False, figsize=None):
    if ax is not None:
        if new_figure:
            raise ValueError(
                "Cannot provide an axis and request a new figure."
            )

        return ax

    if new_figure or not plt.get_fignums():
        _, ax = plt.subplots(figsize=figsize)
        return ax

    return plt.gca()


def _configure_axis(
    ax,
    *,
    title=None,
    x_label=None,
    y_label=None,
    x_lim=None,
    y_lim=None,
    grid=True,
):
    if title is not None:
        ax.set_title(title)

    if x_label is not None:
        ax.set_xlabel(x_label)

    if y_label is not None:
        ax.set_ylabel(y_label)

    if x_lim is not None:
        ax.set_xlim(x_lim)

    if y_lim is not None:
        ax.set_ylim(y_lim)

    ax.grid(grid)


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
    new_figure=False,
    figsize=(10, 5),
    grid=True,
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

    if label is not None:
        ax.legend()

    return ax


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
    new_figure=False,
    figsize=None,
    grid=True,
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

    if label is not None:
        ax.legend()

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
    new_figure=False,
    figsize=None,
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

    mesh = ax.pcolormesh(
        X,
        Y,
        Z,
        shading="auto",
        **kwargs,
    )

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
    figsize=None,
    **kwargs,
):
    ax = _get_axis(
        ax,
        new_figure=new_figure,
        figsize=figsize,
    )

    ax.axvline(x=x, label=label, **kwargs)

    if label is not None:
        ax.legend()

    return ax


def plot_line_horizontal(
    y,
    *,
    label=None,
    ax=None,
    new_figure=False,
    figsize=None,
    **kwargs,
):
    ax = _get_axis(
        ax,
        new_figure=new_figure,
        figsize=figsize,
    )

    ax.axhline(y=y, label=label, **kwargs)

    if label is not None:
        ax.legend()

    return ax


def plot_show():
    plt.show()


__all__ = [
    "plot_line",
    "plot_line_vertical",
    "plot_line_horizontal",
    "plot_scatter",
    "plot_2d",
    "plot_show",
]