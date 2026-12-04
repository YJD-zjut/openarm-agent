#!/usr/bin/env python3
"""Plot reference vs actual TCP trajectory from an openarm_traj_track log.

Produces two figures:
  track_3d.png   3-D path comparison (reference dashed, actual solid) + error colouring
  track_axes.png X/Y/Z vs time, plus the Cartesian error magnitude
"""
import argparse
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from mpl_toolkits.mplot3d import Axes3D  # noqa: F401


def load(path):
    data = np.genfromtxt(path, delimiter=',', names=True)
    return data


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--log', type=Path, required=True)
    ap.add_argument('--outdir', type=Path, default=None)
    ap.add_argument('--title', default='OpenArm trajectory tracking')
    args = ap.parse_args()

    d = load(args.log)
    outdir = args.outdir or args.log.parent
    outdir.mkdir(parents=True, exist_ok=True)

    t = d['t']
    rx, ry, rz = d['rx'] * 1000, d['ry'] * 1000, d['rz'] * 1000      # mm
    tx, ty, tz = d['tx'] * 1000, d['ty'] * 1000, d['tz'] * 1000      # mm
    err = np.sqrt((tx - rx) ** 2 + (ty - ry) ** 2 + (tz - rz) ** 2)
    jerr = d['joint_err_max']

    # ---------------- 3-D comparison ----------------
    fig = plt.figure(figsize=(9, 7.5))
    ax = fig.add_subplot(111, projection='3d')
    ax.plot(rx, ry, rz, '--', color='#888888', lw=1.6, label='reference (ideal)')
    ax.plot(tx, ty, tz, '-', color='#1f77b4', lw=1.2, label='actual (measured)')
    p = ax.scatter(tx, ty, tz, c=err, cmap='viridis', s=6, zorder=3)
    ax.scatter([rx[0]], [ry[0]], [rz[0]], marker='o', s=70, color='green', label='start')
    ax.scatter([rx[-1]], [ry[-1]], [rz[-1]], marker='X', s=90, color='red', label='end')
    cb = fig.colorbar(p, ax=ax, pad=0.10, shrink=0.75)
    cb.set_label('tracking error (mm)')
    ax.set_xlabel('X (mm)'); ax.set_ylabel('Y (mm)'); ax.set_zlabel('Z (mm)')
    ax.set_title(f'{args.title}\n3-D TCP path: reference vs actual')
    ax.legend(loc='upper left', fontsize=9)
    ax.view_init(elev=22, azim=-58)
    fig.tight_layout()
    f3d = outdir / 'track_3d.png'
    fig.savefig(f3d, dpi=150)
    plt.close(fig)

    # ---------------- per-axis + error ----------------
    fig, axes = plt.subplots(4, 1, figsize=(10, 11), sharex=True)
    for ax, ref, act, name, unit in (
        (axes[0], rx, tx, 'X', 'mm'),
        (axes[1], ry, ty, 'Y', 'mm'),
        (axes[2], rz, tz, 'Z', 'mm'),
    ):
        ax.plot(t, ref, '--', color='#888888', lw=1.5, label='reference')
        ax.plot(t, act, '-', color='#1f77b4', lw=1.1, label='actual')
        ax.set_ylabel(f'{name} ({unit})')
        ax.grid(alpha=0.3)
        ax.legend(loc='upper right', fontsize=8)
        d_err = act - ref
        ax2 = ax.twinx()
        ax2.fill_between(t, 0, d_err, color='#d62728', alpha=0.15)
        ax2.set_ylabel(f'err {name} (mm)', color='#d62728', fontsize=8)
        ax2.tick_params(axis='y', labelcolor='#d62728', labelsize=8)
        lim = max(np.abs(d_err).max() * 3.0, 0.5)
        ax2.set_ylim(-lim, lim)

    ax = axes[3]
    ax.plot(t, err, '-', color='#2ca02c', lw=1.2, label='|Cartesian error|')
    ax.fill_between(t, 0, err, color='#2ca02c', alpha=0.15)
    ax.axhline(err.mean(), ls=':', color='k', lw=1, label=f'mean {err.mean():.2f} mm')
    ax.set_ylabel('|error| (mm)'); ax.set_xlabel('time (s)')
    ax.grid(alpha=0.3)
    ax.legend(loc='upper right', fontsize=8)
    ax.set_title(f'max {err.max():.2f} mm | rms {np.sqrt((err**2).mean()):.2f} mm | '
                 f'joint rms {np.sqrt((jerr**2).mean())*180/np.pi:.2f} deg')
    fig.suptitle(f'{args.title}: per-axis tracking', fontsize=12)
    fig.tight_layout()
    fax = outdir / 'track_axes.png'
    fig.savefig(fax, dpi=150)
    plt.close(fig)

    print(f'3-D figure : {f3d}')
    print(f'axis figure: {fax}')
    print(f'error      : max {err.max():.2f} mm  rms {np.sqrt((err**2).mean()):.2f} mm  '
          f'joint rms {np.sqrt((jerr**2).mean())*180/np.pi:.2f} deg  samples {len(t)}')


if __name__ == '__main__':
    main()
