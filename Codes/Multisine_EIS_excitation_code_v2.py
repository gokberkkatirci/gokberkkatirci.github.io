from dataclasses import dataclass
from time import perf_counter

import numpy as np
import matplotlib.pyplot as plt
from matplotlib.animation import FuncAnimation
from matplotlib.ticker import FuncFormatter
from matplotlib.widgets import Button, TextBox


@dataclass
class SweepConfig:
    f_min: float = 0.01
    f_max: float = 100000.0
    points_per_decade: int = 20
    num_cycles: int = 5
    current_amplitude: float = 1.0
    current_axis_limit: float = 1.2
    time_window_size: float = 200.0
    interval_ms: int = 120
    display_sample_rate_hz: float = 350.0
    max_segment_points: int = 2500


@dataclass
class ECMParameters:
    inductance_h: float = 1e-7
    rs_ohm: float = 0.11
    rct_ohm: float = 0.5
    cpe_q: float = 1e-2
    cpe_alpha: float = 0.8
    warburg_sigma: float = 0.02


def generate_frequencies(f_min, f_max, points_per_decade):
    """Generate descending logarithmically spaced frequencies."""

    if f_min <= 0 or f_max <= 0:
        raise ValueError("Frequency bounds must be positive.")
    if f_min >= f_max:
        raise ValueError("Minimum frequency must be smaller than maximum frequency.")
    if points_per_decade <= 0:
        raise ValueError("Points per decade must be positive.")

    num_decades = np.log10(f_max) - np.log10(f_min)
    num_freqs = max(2, int(num_decades * points_per_decade) + 1)
    return np.logspace(np.log10(f_max), np.log10(f_min), num_freqs)


def format_frequency(freq):
    """Format frequency using engineering-style units."""

    if freq >= 1_000_000:
        return f"{freq / 1_000_000:g} MHz"
    if freq >= 1000:
        return f"{freq / 1000:g} kHz"
    if freq < 1:
        return f"{freq * 1000:g} mHz"
    return f"{freq:g} Hz"


def format_frequency_tick(value, _position):
    """Format log-axis tick labels as mHz, Hz, kHz, or MHz."""

    if value <= 0:
        return ""
    return format_frequency(value)


def format_duration(seconds):
    """Format seconds with a compact real-time duration label."""

    seconds = float(seconds)
    if seconds >= 60:
        return f"{seconds:.1f} s ({seconds / 60:.1f} min)"
    if seconds >= 1:
        return f"{seconds:.1f} s"
    return f"{seconds * 1000:.0f} ms"


def cpe_impedance(omega, q_value, alpha):
    """Return constant phase element impedance."""

    omega = np.asarray(omega, dtype=float)
    if q_value <= 0:
        return np.full_like(omega, np.inf, dtype=complex)
    return 1.0 / (q_value * (1j * omega) ** alpha)


def warburg_impedance(omega, sigma):
    """Return semi-infinite Warburg impedance."""

    omega = np.asarray(omega, dtype=float)
    if sigma == 0:
        return np.zeros_like(omega, dtype=complex)
    return sigma / np.sqrt(1j * omega)


def equivalent_circuit_impedance(frequencies, params):
    """Return Z = Rs + jwL + ((Rct + Zw) || Zcpe)."""

    frequencies = np.asarray(frequencies, dtype=float)
    omega = 2 * np.pi * frequencies

    z_l = 1j * omega * params.inductance_h
    z_cpe = cpe_impedance(omega, params.cpe_q, params.cpe_alpha)
    z_w = warburg_impedance(omega, params.warburg_sigma)
    z_charge_transfer = params.rct_ohm + z_w
    z_parallel = 1.0 / (1.0 / z_charge_transfer + 1.0 / z_cpe)

    return params.rs_ohm + z_l + z_parallel


class MultisineEISDashboard:
    def __init__(self):
        self.sweep_config = SweepConfig()
        self.ecm_params = ECMParameters()

        self.fig = plt.figure(figsize=(23, 9.5))
        self.fig.patch.set_facecolor("#f4f7fb")
        try:
            self.fig.canvas.manager.set_window_title(
                "Multisine EIS Excitation and ECM Response"
            )
        except AttributeError:
            pass

        self.fig.suptitle(
            "Galvanostatic EIS Excitation with Equivalent Circuit Response",
            fontsize=16,
        )

        grid = self.fig.add_gridspec(
            2,
            3,
            left=0.25,
            right=0.98,
            bottom=0.10,
            top=0.90,
            width_ratios=(1.45, 1.35, 1.45),
            wspace=0.35,
            hspace=0.32,
        )

        self.ax_current = self.fig.add_subplot(grid[0, 0])
        self.ax_progress = self.fig.add_subplot(grid[1, 0])
        self.ax_nyquist = self.fig.add_subplot(grid[:, 1])
        self.ax_bode_mag = self.fig.add_subplot(grid[0, 2])
        self.ax_bode_phase = self.fig.add_subplot(grid[1, 2])

        self.text_boxes = {}
        self.status_text = None
        self._build_controls()
        self._initialize_artists()
        self.reset_simulation()

        self.animation = FuncAnimation(
            self.fig,
            self.update,
            interval=self.sweep_config.interval_ms,
            blit=False,
            cache_frame_data=False,
        )

    def _build_controls(self):
        control_ax = self.fig.add_axes((0.012, 0.065, 0.215, 0.865))
        control_ax.axis("off")
        control_ax.set_facecolor("#eef3f9")
        control_ax.text(
            0.0,
            1.015,
            "Simulation Parameters",
            fontsize=15,
            weight="bold",
            color="#111827",
            clip_on=False,
        )
        control_ax.text(
            0.0,
            0.982,
            "Edit values, then press Re-run.",
            fontsize=10,
            color="#4b5563",
            clip_on=False,
        )

        rows = [
            ("Sweep", None, None),
            ("f min [Hz]", "f_min", self.sweep_config.f_min),
            ("f max [Hz]", "f_max", self.sweep_config.f_max),
            ("points/dec", "points_per_decade", self.sweep_config.points_per_decade),
            ("cycles/point", "num_cycles", self.sweep_config.num_cycles),
            ("I amp [A]", "current_amplitude", self.sweep_config.current_amplitude),
            ("I axis [A]", "current_axis_limit", self.sweep_config.current_axis_limit),
            ("window [s]", "time_window_size", self.sweep_config.time_window_size),
            ("ECM", None, None),
            ("L [H]", "inductance_h", self.ecm_params.inductance_h),
            ("Rs [Ohm]", "rs_ohm", self.ecm_params.rs_ohm),
            ("Rct [Ohm]", "rct_ohm", self.ecm_params.rct_ohm),
            ("CPE Q", "cpe_q", self.ecm_params.cpe_q),
            ("CPE alpha", "cpe_alpha", self.ecm_params.cpe_alpha),
            ("Warburg sigma", "warburg_sigma", self.ecm_params.warburg_sigma),
        ]

        top = 0.875
        row_height = 0.050
        for row_index, (label, key, value) in enumerate(rows):
            y_pos = top - row_index * row_height
            if key is None:
                section_ax = self.fig.add_axes((0.020, y_pos, 0.190, 0.034))
                section_ax.axis("off")
                section_ax.text(
                    0.0, 0.30, label, fontsize=12, weight="bold", color="#1f2937"
                )
                continue

            label_ax = self.fig.add_axes((0.020, y_pos, 0.102, 0.034))
            label_ax.axis("off")
            label_ax.text(0.0, 0.33, label, fontsize=9.5, color="#374151")

            box_ax = self.fig.add_axes((0.126, y_pos, 0.085, 0.034))
            textbox = TextBox(box_ax, "", initial=f"{value:g}")
            box_ax.set_facecolor("#ffffff")
            for spine in box_ax.spines.values():
                spine.set_edgecolor("#cbd5e1")
                spine.set_linewidth(1.0)
            textbox.text_disp.set_fontsize(9.5)
            textbox.text_disp.set_color("#111827")
            self.text_boxes[key] = textbox

        button_ax = self.fig.add_axes((0.036, 0.020, 0.150, 0.046))
        self.rerun_button = Button(button_ax, "Re-run simulation")
        button_ax.set_facecolor("#2563eb")
        self.rerun_button.hovercolor = "#1d4ed8"
        self.rerun_button.label.set_color("white")
        self.rerun_button.label.set_fontsize(10)
        self.rerun_button.label.set_weight("bold")
        self.rerun_button.on_clicked(self.on_rerun_clicked)

        self.status_text = control_ax.text(
            0.0,
            0.115,
            "",
            fontsize=9.3,
            color="#374151",
            verticalalignment="top",
            wrap=True,
        )

    def _initialize_artists(self):
        (self.current_line,) = self.ax_current.plot([], [], color="tab:blue", lw=1.4)
        self.current_freq_text = self.ax_current.text(
            0.02,
            0.92,
            "",
            transform=self.ax_current.transAxes,
            fontsize=10,
            verticalalignment="top",
            bbox={"boxstyle": "round,pad=0.35", "fc": "white", "alpha": 0.8},
        )

        self.pending_freq_points = None
        (self.measured_freq_points,) = self.ax_progress.plot(
            [],
            [],
            "o",
            color="tab:green",
            label="Measured",
        )
        (self.current_freq_marker,) = self.ax_progress.plot(
            [],
            [],
            "o",
            color="tab:red",
            markersize=10,
            label="Next complete",
        )

        (self.nyquist_pending,) = self.ax_nyquist.plot(
            [],
            [],
            "o",
            color="lightgray",
            label="Pending",
            markersize=4,
        )
        (self.nyquist_measured,) = self.ax_nyquist.plot(
            [],
            [],
            "o-",
            color="tab:green",
            label="Measured",
            markersize=4,
        )
        (self.nyquist_current,) = self.ax_nyquist.plot(
            [],
            [],
            "o",
            color="tab:red",
            label="Next complete",
            markersize=9,
        )

        (self.bode_mag_pending,) = self.ax_bode_mag.loglog(
            [],
            [],
            "o",
            color="lightgray",
            label="Pending",
            markersize=4,
        )
        (self.bode_mag_measured,) = self.ax_bode_mag.loglog(
            [],
            [],
            "o-",
            color="tab:green",
            label="Measured",
            markersize=4,
        )
        (self.bode_mag_current,) = self.ax_bode_mag.loglog(
            [],
            [],
            "o",
            color="tab:red",
            label="Next complete",
            markersize=9,
        )

        (self.bode_phase_pending,) = self.ax_bode_phase.semilogx(
            [],
            [],
            "o",
            color="lightgray",
            label="Pending",
            markersize=4,
        )
        (self.bode_phase_measured,) = self.ax_bode_phase.semilogx(
            [],
            [],
            "o-",
            color="tab:green",
            label="Measured",
            markersize=4,
        )
        (self.bode_phase_current,) = self.ax_bode_phase.semilogx(
            [],
            [],
            "o",
            color="tab:red",
            label="Next complete",
            markersize=9,
        )

    def read_user_config(self):
        sweep = SweepConfig(
            f_min=self._read_float("f_min"),
            f_max=self._read_float("f_max"),
            points_per_decade=self._read_int("points_per_decade"),
            num_cycles=self._read_int("num_cycles"),
            current_amplitude=self._read_float("current_amplitude"),
            current_axis_limit=self._read_float("current_axis_limit"),
            time_window_size=self._read_float("time_window_size"),
            interval_ms=self.sweep_config.interval_ms,
            display_sample_rate_hz=self.sweep_config.display_sample_rate_hz,
            max_segment_points=self.sweep_config.max_segment_points,
        )
        ecm = ECMParameters(
            inductance_h=self._read_float("inductance_h"),
            rs_ohm=self._read_float("rs_ohm"),
            rct_ohm=self._read_float("rct_ohm"),
            cpe_q=self._read_float("cpe_q"),
            cpe_alpha=self._read_float("cpe_alpha"),
            warburg_sigma=self._read_float("warburg_sigma"),
        )
        self._validate_config(sweep, ecm)
        return sweep, ecm

    def reset_simulation(self):
        self.frequencies = generate_frequencies(
            self.sweep_config.f_min,
            self.sweep_config.f_max,
            self.sweep_config.points_per_decade,
        )
        self.impedance = equivalent_circuit_impedance(self.frequencies, self.ecm_params)
        self.frequency_completion_times = (
            self.sweep_config.num_cycles / self.frequencies
        )
        self.total_duration = float(np.max(self.frequency_completion_times))
        self.stepped_duration = float(np.sum(self.frequency_completion_times))
        self.multisine_phases = self._make_multisine_phases(len(self.frequencies))
        self.multisine_peak_scale = self._estimate_multisine_peak_scale()

        self.elapsed_time = 0.0
        self.wall_clock_previous = None
        self.time_data = np.array([], dtype=float)
        self.current_data = np.array([], dtype=float)
        self.measured_indices = []
        self.current_index = None
        self.running = True

        self._update_measurement_state()
        self._configure_axes()
        self._set_pending_data()
        self._set_measured_data()
        self._set_current_markers(self.current_index)
        self.status_text.set_text(
            "Ready\n"
            f"True multisine record: {format_duration(self.total_duration)}\n"
            f"Stepped-sine estimate: {format_duration(self.stepped_duration)}"
        )
        self.fig.canvas.draw_idle()

    def _configure_axes(self):
        self.ax_current.clear()
        (self.current_line,) = self.ax_current.plot([], [], color="tab:blue", lw=1.4)
        self.current_freq_text = self.ax_current.text(
            0.02,
            0.92,
            "",
            transform=self.ax_current.transAxes,
            fontsize=10,
            verticalalignment="top",
            bbox={"boxstyle": "round,pad=0.35", "fc": "white", "alpha": 0.8},
        )
        self.ax_current.set_title("Applied Multisine Current")
        self.ax_current.set_xlabel("Time [s]")
        self.ax_current.set_ylabel("Current [A]")
        self.ax_current.set_xlim(0, self.sweep_config.time_window_size)
        self.ax_current.set_ylim(
            -self.sweep_config.current_axis_limit,
            self.sweep_config.current_axis_limit,
        )
        self.ax_current.grid(True)

        self.ax_progress.clear()
        self.ax_progress.set_title("Multisine Acquisition Progress")
        self.ax_progress.set_xlabel("Frequency")
        self.ax_progress.set_yticks([])
        self.ax_progress.set_xscale("log")
        self.ax_progress.set_xlim(
            self.sweep_config.f_max * 1.1, self.sweep_config.f_min * 0.9
        )
        self._apply_frequency_axis_format(self.ax_progress)
        self.ax_progress.grid(True, which="both", linestyle="--", alpha=0.5)
        (self.pending_freq_points,) = self.ax_progress.plot(
            [], [], "o", color="lightgray", label="Pending"
        )
        (self.measured_freq_points,) = self.ax_progress.plot(
            [], [], "o", color="tab:green", label="Measured"
        )
        (self.current_freq_marker,) = self.ax_progress.plot(
            [], [], "o", color="tab:red", markersize=10, label="Next complete"
        )
        self.ax_progress.legend(loc="upper left", ncol=3, fontsize=8)

        self.ax_nyquist.clear()
        self.ax_nyquist.set_title("Nyquist Response")
        self.ax_nyquist.set_xlabel("Z_real [Ohm]")
        self.ax_nyquist.set_ylabel("-Z_imag [Ohm]")
        self.ax_nyquist.grid(True, linestyle="--", alpha=0.5)
        self.ax_nyquist.set_aspect("equal", adjustable="box")
        self._set_nyquist_limits()
        (self.nyquist_pending,) = self.ax_nyquist.plot(
            [], [], "o", color="lightgray", label="Pending", markersize=4
        )
        (self.nyquist_measured,) = self.ax_nyquist.plot(
            [], [], "o-", color="tab:green", label="Measured", markersize=4
        )
        (self.nyquist_current,) = self.ax_nyquist.plot(
            [], [], "o", color="tab:red", label="Next complete", markersize=9
        )
        self.ax_nyquist.legend(fontsize=8)

        self.ax_bode_mag.clear()
        self.ax_bode_mag.set_title("Bode Magnitude")
        self.ax_bode_mag.set_ylabel("|Z| [Ohm]")
        self.ax_bode_mag.set_xscale("log")
        self.ax_bode_mag.set_yscale("log")
        self.ax_bode_mag.set_xlim(self.sweep_config.f_min, self.sweep_config.f_max)
        self._apply_frequency_axis_format(self.ax_bode_mag)
        self.ax_bode_mag.grid(True, which="both", linestyle="--", alpha=0.5)
        (self.bode_mag_pending,) = self.ax_bode_mag.plot(
            [], [], "o", color="lightgray", label="Pending", markersize=4
        )
        (self.bode_mag_measured,) = self.ax_bode_mag.plot(
            [], [], "o-", color="tab:green", label="Measured", markersize=4
        )
        (self.bode_mag_current,) = self.ax_bode_mag.plot(
            [], [], "o", color="tab:red", label="Next complete", markersize=9
        )
        self.ax_bode_mag.legend(fontsize=8)

        self.ax_bode_phase.clear()
        self.ax_bode_phase.set_title("Bode Phase")
        self.ax_bode_phase.set_xlabel("Frequency [Hz]")
        self.ax_bode_phase.set_ylabel("Phase [deg]")
        self.ax_bode_phase.set_xscale("log")
        self.ax_bode_phase.set_xlim(self.sweep_config.f_min, self.sweep_config.f_max)
        self._apply_frequency_axis_format(self.ax_bode_phase)
        self.ax_bode_phase.grid(True, which="both", linestyle="--", alpha=0.5)
        (self.bode_phase_pending,) = self.ax_bode_phase.plot(
            [], [], "o", color="lightgray", label="Pending", markersize=4
        )
        (self.bode_phase_measured,) = self.ax_bode_phase.plot(
            [], [], "o-", color="tab:green", label="Measured", markersize=4
        )
        (self.bode_phase_current,) = self.ax_bode_phase.plot(
            [], [], "o", color="tab:red", label="Next complete", markersize=9
        )
        self.ax_bode_phase.legend(fontsize=8)

        self._set_bode_limits()

    @staticmethod
    def _apply_frequency_axis_format(axis):
        axis.xaxis.set_major_formatter(FuncFormatter(format_frequency_tick))

    def _set_pending_data(self):
        pending_idx = self._pending_indices()
        if pending_idx.size == 0:
            empty = np.array([])
            self.pending_freq_points.set_data(empty, empty)
            self.nyquist_pending.set_data(empty, empty)
            self.bode_mag_pending.set_data(empty, empty)
            self.bode_phase_pending.set_data(empty, empty)
            return

        pending_f = self.frequencies[pending_idx]
        pending_z = self.impedance[pending_idx]
        self.pending_freq_points.set_data(pending_f, np.zeros_like(pending_f))
        self.nyquist_pending.set_data(pending_z.real, -pending_z.imag)
        self.bode_mag_pending.set_data(pending_f, np.abs(pending_z))
        self.bode_phase_pending.set_data(
            pending_f, np.angle(pending_z, deg=True)
        )

    def _set_measured_data(self):
        if not self.measured_indices:
            empty = np.array([])
            self.measured_freq_points.set_data(empty, empty)
            self.nyquist_measured.set_data(empty, empty)
            self.bode_mag_measured.set_data(empty, empty)
            self.bode_phase_measured.set_data(empty, empty)
            return

        idx = np.array(self.measured_indices, dtype=int)
        measured_f = self.frequencies[idx]
        measured_z = self.impedance[idx]
        self.measured_freq_points.set_data(measured_f, np.zeros_like(measured_f))
        self.nyquist_measured.set_data(measured_z.real, -measured_z.imag)
        self.bode_mag_measured.set_data(measured_f, np.abs(measured_z))
        self.bode_phase_measured.set_data(measured_f, np.angle(measured_z, deg=True))

    def _set_current_markers(self, index):
        if index is None:
            empty = np.array([])
            self.current_freq_marker.set_data(empty, empty)
            self.nyquist_current.set_data(empty, empty)
            self.bode_mag_current.set_data(empty, empty)
            self.bode_phase_current.set_data(empty, empty)
            return

        frequency = self.frequencies[index]
        impedance = self.impedance[index]
        self.current_freq_marker.set_data([frequency], [0])
        self.nyquist_current.set_data([impedance.real], [-impedance.imag])
        self.bode_mag_current.set_data([frequency], [abs(impedance)])
        self.bode_phase_current.set_data([frequency], [np.angle(impedance, deg=True)])

    def _pending_indices(self):
        measured_mask = np.zeros(len(self.frequencies), dtype=bool)
        if self.measured_indices:
            measured_mask[np.array(self.measured_indices, dtype=int)] = True
        return np.flatnonzero(~measured_mask)

    def _update_measurement_state(self):
        measured_mask = self.elapsed_time >= self.frequency_completion_times
        self.measured_indices = np.flatnonzero(measured_mask).tolist()

        pending_indices = np.flatnonzero(~measured_mask)
        if pending_indices.size == 0:
            self.current_index = None
            return

        pending_completion_times = self.frequency_completion_times[pending_indices]
        next_position = int(np.argmin(pending_completion_times))
        self.current_index = int(pending_indices[next_position])

    @staticmethod
    def _make_multisine_phases(num_frequencies):
        """Return deterministic Schroeder-style phases for lower crest factor."""

        indices = np.arange(num_frequencies, dtype=float)
        return -np.pi * indices * (indices - 1.0) / max(num_frequencies, 1)

    def _estimate_multisine_peak_scale(self):
        """Estimate a stable peak scale for normalized display current."""

        sample_count = int(
            np.clip(
                self.total_duration * self.sweep_config.display_sample_rate_hz,
                5000,
                80000,
            )
        )
        sample_times = np.linspace(
            0.0,
            self.total_duration,
            sample_count,
            endpoint=False,
        )
        max_abs = 0.0
        chunk_size = 2048

        for start in range(0, sample_count, chunk_size):
            stop = start + chunk_size
            raw = self._raw_multisine_waveform(sample_times[start:stop])
            max_abs = max(max_abs, float(np.max(np.abs(raw))))

        return max(max_abs * 1.02, np.finfo(float).eps)

    def _raw_multisine_waveform(self, time_values):
        phase = (
            2.0
            * np.pi
            * self.frequencies[:, np.newaxis]
            * time_values[np.newaxis, :]
            + self.multisine_phases[:, np.newaxis]
        )
        return np.sum(np.sin(phase), axis=0)

    def _timing_status_text(self, label):
        remaining = max(0.0, self.total_duration - self.elapsed_time)
        speedup = self.stepped_duration / self.total_duration
        return (
            f"{label}\n"
            f"Elapsed: {format_duration(self.elapsed_time)} / "
            f"{format_duration(self.total_duration)}\n"
            f"Remaining: {format_duration(remaining)}\n"
            f"Stepped estimate: {format_duration(self.stepped_duration)} "
            f"({speedup:.1f}x longer)"
        )

    def update(self, _):
        if not self.running:
            return []

        now = perf_counter()
        if self.wall_clock_previous is None:
            self.wall_clock_previous = now
            self.status_text.set_text(self._timing_status_text("Running"))
            return []

        delta_t = max(0.0, now - self.wall_clock_previous)
        self.wall_clock_previous = now

        if delta_t == 0:
            return []

        previous_elapsed_time = self.elapsed_time
        self.elapsed_time = min(self.total_duration, self.elapsed_time + delta_t)
        time_segment, current_segment = self._make_current_segment(
            previous_elapsed_time, self.elapsed_time
        )
        self._append_current_segment(time_segment, current_segment)
        self._update_measurement_state()

        if self.elapsed_time >= self.total_duration:
            self.running = False
            self.measured_indices = list(range(len(self.frequencies)))
            self._set_current_markers(None)
            self.current_freq_text.set_text("Multisine record complete")
            self._set_pending_data()
            self._set_measured_data()
            self.status_text.set_text(self._timing_status_text("Complete"))
            self.fig.canvas.draw_idle()
            return []

        self.current_line.set_data(self.time_data, self.current_data)
        self._update_current_axis()
        current_freq = self.frequencies[self.current_index]
        remaining_point_time = (
            self.frequency_completion_times[self.current_index] - self.elapsed_time
        )
        self.current_freq_text.set_text(
            "All frequencies active\n"
            f"Next complete: {format_frequency(current_freq)}\n"
            f"Point {self.current_index + 1}/{len(self.frequencies)}\n"
            f"Next boundary: {format_duration(remaining_point_time)}"
        )

        self._set_pending_data()
        self._set_measured_data()
        self._set_current_markers(self.current_index)
        self.status_text.set_text(self._timing_status_text("Running"))
        return []

    def _make_current_segment(self, start_time, end_time):
        duration = end_time - start_time
        if duration <= 0:
            return np.array([], dtype=float), np.array([], dtype=float)

        num_points = int(
            np.clip(
                duration * self.sweep_config.display_sample_rate_hz,
                2,
                self.sweep_config.max_segment_points,
            )
        )
        time_segment = np.linspace(start_time, end_time, num_points, endpoint=False)
        current_segment = self._current_waveform(time_segment)
        return time_segment, current_segment

    def _current_waveform(self, time_values):
        if time_values.size == 0:
            return np.array([], dtype=float)

        return (
            self.sweep_config.current_amplitude
            * self._raw_multisine_waveform(time_values)
            / self.multisine_peak_scale
        )

    def _append_current_segment(self, time_segment, current_segment):
        if time_segment.size == 0:
            return

        self.time_data = np.concatenate((self.time_data, time_segment))
        self.current_data = np.concatenate((self.current_data, current_segment))

        min_visible_time = max(
            0.0, self.elapsed_time - self.sweep_config.time_window_size
        )
        keep_mask = self.time_data >= min_visible_time
        self.time_data = self.time_data[keep_mask]
        self.current_data = self.current_data[keep_mask]

    def _update_current_axis(self):
        if self.elapsed_time > self.sweep_config.time_window_size:
            self.ax_current.set_xlim(
                self.elapsed_time - self.sweep_config.time_window_size,
                self.elapsed_time,
            )
        else:
            self.ax_current.set_xlim(0, self.sweep_config.time_window_size)

    def _set_nyquist_limits(self):
        x_values = self.impedance.real
        y_values = -self.impedance.imag
        # The same range on both axes gives a square plot with equal scales.
        half_range = 0.58 * max(np.ptp(x_values), np.ptp(y_values), 1e-6)
        x_center = 0.5 * (np.min(x_values) + np.max(x_values))
        y_center = 0.5 * (np.min(y_values) + np.max(y_values))
        self.ax_nyquist.set_xlim(x_center - half_range, x_center + half_range)
        self.ax_nyquist.set_ylim(y_center - half_range, y_center + half_range)

    def _set_bode_limits(self):
        magnitude = np.abs(self.impedance)
        phase = np.angle(self.impedance, deg=True)
        mag_min = max(np.min(magnitude) * 0.8, 1e-9)
        mag_max = max(np.max(magnitude) * 1.2, mag_min * 10)
        phase_span = max(np.ptp(phase), 1.0)
        self.ax_bode_mag.set_ylim(mag_min, mag_max)
        self.ax_bode_phase.set_ylim(
            np.min(phase) - 0.10 * phase_span, np.max(phase) + 0.10 * phase_span
        )

    def on_rerun_clicked(self, _):
        try:
            self.sweep_config, self.ecm_params = self.read_user_config()
        except ValueError as exc:
            self.status_text.set_text(f"Input error: {exc}")
            self.fig.canvas.draw_idle()
            return
        self.reset_simulation()

    def _read_float(self, key):
        try:
            return float(self.text_boxes[key].text)
        except ValueError as exc:
            raise ValueError(f"{key} must be numeric.") from exc

    def _read_int(self, key):
        value = self._read_float(key)
        if not value.is_integer():
            raise ValueError(f"{key} must be an integer.")
        return int(value)

    @staticmethod
    def _validate_config(sweep, ecm):
        if sweep.f_min <= 0 or sweep.f_max <= 0 or sweep.f_min >= sweep.f_max:
            raise ValueError("Use positive frequency bounds with f_min < f_max.")
        if sweep.points_per_decade <= 0 or sweep.num_cycles <= 0:
            raise ValueError("Points per decade and cycles must be positive.")
        if sweep.current_amplitude <= 0 or sweep.current_axis_limit <= 0:
            raise ValueError("Current amplitude and axis limit must be positive.")
        if sweep.time_window_size <= 0:
            raise ValueError("Time window must be positive.")
        if ecm.inductance_h < 0 or ecm.rs_ohm < 0 or ecm.rct_ohm <= 0:
            raise ValueError("Use L >= 0, Rs >= 0, and Rct > 0.")
        if ecm.cpe_q <= 0 or not 0 < ecm.cpe_alpha <= 1:
            raise ValueError("Use Q_cpe > 0 and 0 < alpha_cpe <= 1.")
        if ecm.warburg_sigma < 0:
            raise ValueError("Warburg sigma must be non-negative.")

    def show(self):
        plt.show()


def simulate_eis():
    dashboard = MultisineEISDashboard()
    dashboard.show()


if __name__ == "__main__":
    simulate_eis()
