"""Plot original/revised timings and construction-marker agreement."""
import io
import json
import zipfile

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from revise_timing import DATA, HERE, measurement

plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False})
fig, axes = plt.subplots(2, 2, figsize=(12, 8), constrained_layout=True)
colours = {"low_variability": "#087f8c", "high_variability": "#d06432"}
with zipfile.ZipFile(HERE / "original_csvs.zip") as archive:
    for axis, name, label in zip(axes[0], ["day_01_stride_low_variability.csv", "day_02_stride_high_variability.csv"], colours):
        original = pd.read_csv(io.BytesIO(archive.read(name)))
        revised = pd.read_csv(DATA / name)
        _, old_peaks = measurement(original, name)
        _, new_peaks = measurement(revised, name)
        axis.plot(old_peaks[1:], np.diff(old_peaks), "--", color="#7b8794", label="Original detector intervals")
        axis.plot(new_peaks[1:], np.diff(new_peaks), "o-", ms=3, color=colours[label], label="Revised detector intervals")
        axis.set(title=name.replace(".csv", ""), xlabel="Recording time (s)", ylabel="Detected step interval (s)", ylim=(.45, 1.1))
        axis.legend(fontsize=8)
rows = pd.DataFrame(json.loads((HERE / "validation_report.json").read_text())["recordings"])
for label, group in rows.groupby("condition"):
    axes[1, 0].scatter(group.day, group.after_stride_cv_percent, color=colours[label], label=label.replace("_", " "))
    axes[1, 1].scatter(group.construction_marker_stride_cv_percent, group.after_stride_cv_percent, color=colours[label])
axes[1, 0].axhline(0, linestyle="--", color="#7b8794", label="Original CV (all records)")
axes[1, 0].axvline(18.5, color="#b9c0c9", linestyle=":")
axes[1, 0].axvline(24.5, color="#b9c0c9", linestyle=":")
axes[1, 0].set(title="Same detector, revised raw signals", xlabel="Synthetic day", ylabel="Stride-time CV (%)", ylim=(-.5, 10))
axes[1, 0].legend(fontsize=8)
axes[1, 1].plot([0, 10], [0, 10], "--", color="#7b8794")
axes[1, 1].set(title="Internal construction check (not heel-strike truth)", xlabel="Construction-marker stride CV (%)", ylabel="Detected stride CV (%)", xlim=(0, 10), ylim=(0, 10))
fig.suptitle("Synthetic stride timing revision: fixed timestamps, variable event spacing\nOriginal detector retained only one of two cycle peaks; V3 resolves both at a slower cadence", fontsize=13)
fig.savefig(HERE / "timing_comparison.png", dpi=160)
