
# -------------------------------------------------
if __name__ == "__main__":

    from xscript.tools import (
        plot_grid,
        plot_line,
        plot_report,
        plot_show,
        plot_discard
    )

    rng = np.random.default_rng(0)


    # =================================================
    # signal_fft
    # Time domain -> Frequency domain
    # =================================================

    x = np.linspace(0, 5, 1000, endpoint=False)
    y = 2.0 * np.sin(2 * np.pi * 5.0 * x)

    frequencies, amplitudes = signal_fft(x, y)

    peak_index = np.argmax(amplitudes)

    axes = plot_grid(2, ncols=2)

    plot_line(x,y,
        ax=axes[0],
        title="FFT: time domain",
        x_label="Time [s]",
        y_label="Signal",
    )

    plot_line(
        frequencies,
        amplitudes,
        ax=axes[1],
        title="FFT: frequency domain",
        x_label="Frequency [Hz]",
        y_label="Amplitude",
        x_lim=(0, 15),
    )

    plot_report(
        ("input frequency [Hz]", 5.0),
        ("detected frequency [Hz]", frequencies[peak_index]),
        ("input amplitude", 2.0),
        ("detected amplitude", amplitudes[peak_index]),
        ax=axes[1],
    )


    
    # =================================================
    # signal_filter_savgol
    # Noisy signal -> Smoothed signal
    # =================================================

    x = np.linspace(0, 10, 300)

    y_clean = np.sin(x)
    y_noisy = y_clean + 0.2 * rng.normal(size=x.size)

    y_smooth = signal_filter_savgol(
        y_noisy,
        window_length=21,
        polyorder=2,
    )

    axes = plot_grid(1)

    plot_line(
        x,
        y_noisy,
        ax=axes[0],
        label="noisy",
        title="Savitzky-Golay filter",
        x_label="x",
        y_label="y",
    )

    plot_line(
        x,
        y_smooth,
        ax=axes[0],
        label="smoothed",
    )


    # # =================================================
    # # signal_noise_mad
    # # Residuals -> Robust noise estimate
    # # =================================================
    """Estimate Gaussian noise width robustly using the median absolute deviation (MAD).

    For Gaussian noise, sigma ≈ 1.4826 * MAD.
    MAD is less sensitive to outliers than the standard deviation.
    """

    residuals = np.array([
        -0.10,
        0.05,
        0.02,
        -0.04,
        0.08,
        5.00,
    ])

    median = np.median(residuals)
    mad = np.median(np.abs(residuals - median))
    noise_sigma = signal_noise_mad(residuals)

    axes = plot_grid(1)

    plot_line(
        np.arange(residuals.size),
        residuals,
        ax=axes[0],
        marker="o",
        linestyle="none",
        title="MAD noise estimate",
        x_label="Sample",
        y_label="Residual",
        # legend_loc="upper left"
    )

    plot_line(
        [0, residuals.size - 1],
        [median, median],
        ax=axes[0],
        label="median",
    )

    plot_line(
        [0, residuals.size - 1],
        [median + mad, median + mad],
        ax=axes[0],
        label="median ± MAD",
        linestyle="--",
    )

    plot_line(
        [0, residuals.size - 1],
        [median - mad, median - mad],
        ax=axes[0],
        linestyle="--",
    )

    plot_report(
        ("median", median),
        ("MAD", mad),
        ("estimated sigma", noise_sigma),
        ax=axes[0],
        loc="upper left"
    )


    # =================================================
    # signal_peak_half_width
    # Peak spacing -> Search half-width
    # =================================================

    centers = np.array([2.0, 5.0, 9.0])
    fraction = 0.35

    half_width = signal_peak_half_width(
        centers,
        fraction=fraction,
        method="min",
    )

    axes = plot_grid(1)

    plot_line(
        centers,
        np.zeros_like(centers),
        ax=axes[0],
        marker="o",
        linestyle="none",
        label="peak centers",
        title="Peak search half-width",
        x_label="x",
        y_label="",
        y_lim=(-1, 1),
    )

    # Show the calculated search regions
    for center in centers:
        plot_line(
            [center - half_width, center + half_width],
            [0.2, 0.2],
            ax=axes[0],
            linewidth=4,
        )

    plot_report(
        ("minimum spacing", np.min(np.diff(centers))),
        ("fraction", fraction),
        ("half width", half_width),
        ax=axes[0],
    )

    plot_discard()

    # =================================================
    # signal_noise_estimate
    # Signal -> Smooth -> Residuals -> Baseline noise
    # =================================================

    x = np.linspace(0, 10, 1001)

    centers = np.array([3.0, 7.0])
    peak_half_width = 0.5

    baseline = 1.0 + 0.03 * x

    peaks = (
        -1.0 * np.exp(-((x - 3.0) / 0.15) ** 2)
        -0.8 * np.exp(-((x - 7.0) / 0.20) ** 2)
    )

    true_noise_sigma = 0.05
    noise = true_noise_sigma * rng.normal(size=x.size)

    y = baseline + peaks + noise

    y_smooth = signal_filter_savgol(
        y,
        window_length=21,
        polyorder=2,
    )

    residuals = y - y_smooth

    baseline_mask = extract_baseline_mask(
        x,
        centers,
        peak_half_width,
    )

    estimated_noise_sigma = signal_noise_estimate(
        x,
        y,
        centers,
        peak_half_width,
        window_length=21,
        polyorder=2,
    )

    axes = plot_grid(3, ncols=1)

    plot_line(
        x,
        y,
        ax=axes[0],
        label="signal",
        title="Noise estimate: signal",
        x_label="x",
        y_label="y",
    )

    plot_line(
        x,
        y_smooth,
        ax=axes[0],
        label="smoothed",
    )

    plot_line(
        x,
        residuals,
        ax=axes[1],
        title="Savitzky-Golay residuals",
        x_label="x",
        y_label="Residual",
    )

    plot_line(
        x,
        baseline_mask.astype(int),
        ax=axes[2],
        title="Baseline mask",
        x_label="x",
        y_label="Mask",
        y_lim=(-0.1, 1.1),
    )

    plot_report(
        ("true noise sigma", true_noise_sigma),
        ("estimated sigma", estimated_noise_sigma),
        ax=axes[1],
    )


    plot_discard()


    # =================================================
    # signal_frequency_offset
    # Expected peaks -> Measured common shift
    # =================================================

    x = np.linspace(0, 10, 1001)

    expected_centers = np.array([3.0, 7.0])

    true_offset = 0.20

    measured_centers = expected_centers + true_offset

    y = (
        -np.exp(-((x - measured_centers[0]) / 0.15) ** 2)
        -np.exp(-((x - measured_centers[1]) / 0.15) ** 2)
    )

    estimated_offset = signal_frequency_offset(
        x,
        y,
        expected_centers,
        half_width=0.5,
        peak_type="minimum",
    )

    estimated_centers = expected_centers + estimated_offset

    axes = plot_grid(1)

    plot_line(
        x,
        y,
        ax=axes[0],
        label="measured signal",
        title="Frequency offset",
        x_label="x",
        y_label="Signal",
    )

    y_min = np.min(y)
    y_max = np.max(y)

    # Expected centers
    plot_line(
        [
            expected_centers[0],
            expected_centers[0],
            np.nan,
            expected_centers[1],
            expected_centers[1],
        ],
        [
            y_min,
            y_max,
            np.nan,
            y_min,
            y_max,
        ],
        ax=axes[0],
        linestyle="--",
        label="expected centers",
    )

    # Estimated centers
    plot_line(
        [
            estimated_centers[0],
            estimated_centers[0],
            np.nan,
            estimated_centers[1],
            estimated_centers[1],
        ],
        [
            y_min,
            y_max,
            np.nan,
            y_min,
            y_max,
        ],
        ax=axes[0],
        linestyle=":",
        label="estimated centers",
    )

    plot_report(
        ("true offset", true_offset),
        ("estimated offset", estimated_offset),
        ax=axes[0],
    )
    # =================================================
    # Show all figures
    # =================================================

    plot_show()