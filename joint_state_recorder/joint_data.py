# SPDX-FileCopyrightText: 2026 Akira Niitsuma
# SPDX-License-Identifier: MIT

import csv
import math
import os

import matplotlib
# AggじゃないとCIで落ちる
matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402

TIME_COLUMN = 'time'


def is_valid_speed(speed):
    if isinstance(speed, bool) or not isinstance(speed, (int, float)):
        return False
    try:
        speed = float(speed)
    except OverflowError:
        return False
    return math.isfinite(speed) and speed > 0.0


def parse_joint_state(names, positions):
    if len(names) == 0:
        return None, 'name is empty'
    if len(positions) < len(names):
        return None, f'position has {len(positions)} values for {len(names)} names'
    if '' in names:
        return None, 'name contains an empty string'
    if len(set(names)) != len(names):
        return None, f'name has duplicates: {list(names)}'
    values = {}
    for name, position in zip(names, positions):
        if not math.isfinite(position):
            return None, f'position of {name} is {position}'
        values[name] = float(position)
    return values, ''


def check_output_dir(path):
    if not isinstance(path, str) or not path:
        return f'output_dir must be a non-empty string (got {path!r})'
    path = os.path.expanduser(path)
    if not os.path.isdir(path):
        return f'output_dir is not a directory: {path}'
    if not os.access(path, os.W_OK | os.X_OK):
        return f'output_dir is not writable: {path}'
    return ''


def make_output_stem(output_dir, now):
    base = os.path.join(output_dir, now.strftime('joint_states_%Y%m%d_%H%M%S'))
    stem = base
    number = 1
    while any(os.path.exists(stem + ext) for ext in ('.csv', '.png', '.txt')):
        number += 1
        stem = f'{base}_{number}'
    return stem


def write_csv(path, joint_names, rows):
    with open(path, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f, lineterminator='\n')
        writer.writerow([TIME_COLUMN] + list(joint_names))
        writer.writerows(rows)


def read_csv(path):
    try:
        with open(path, newline='', encoding='utf-8-sig') as f:
            reader = csv.reader(f)
            lines = [(reader.line_num, row) for row in reader if row]
    except (OSError, UnicodeDecodeError, csv.Error) as e:
        raise ValueError(f'cannot read {path}: {e}') from None

    if not lines:
        raise ValueError(f'{path} is empty')
    header = lines[0][1]
    if len(header) < 2 or header[0] != TIME_COLUMN:
        raise ValueError(f'{path}: the header must be "time,<joint1>,<joint2>,..."')
    joint_names = header[1:]
    if '' in joint_names or len(set(joint_names)) != len(joint_names):
        raise ValueError(f'{path}: joint names in the header must be non-empty and unique')
    if len(lines) == 1:
        raise ValueError(f'{path} has a header but no data rows')

    rows = []
    for line_num, row in lines[1:]:
        where = f'{path} line {line_num}'
        if len(row) != len(header):
            raise ValueError(f'{where}: expected {len(header)} columns, got {len(row)}')
        try:
            values = [float(cell) for cell in row]
        except (ValueError, OverflowError):
            raise ValueError(f'{where}: contains a value that is not a number') from None
        if not all(math.isfinite(value) for value in values):
            raise ValueError(f'{where}: contains NaN, inf or a too large value')
        if rows and values[0] < rows[-1][0]:
            raise ValueError(f'{where}: time goes backwards')
        rows.append(values)
    return joint_names, rows


def compute_stats(joint_names, rows):
    stats = []
    for i, name in enumerate(joint_names):
        values = [row[i + 1] for row in rows]
        # デカい値でinf回避
        mean = sum(value / len(values) for value in values)
        stats.append((name, min(values), max(values), mean))
    return stats


def format_stats(joint_names, rows):
    lines = [
        f'samples: {len(rows)}',
        f'duration [s]: {rows[-1][0] - rows[0][0]:.3f}',
        'joint: min [rad], max [rad], mean [rad]',
    ]
    for name, low, high, mean in compute_stats(joint_names, rows):
        lines.append(f'{name}: {low:.6f}, {high:.6f}, {mean:.6f}')
    return '\n'.join(lines) + '\n'


def write_stats(path, joint_names, rows):
    with open(path, 'w', encoding='utf-8') as f:
        f.write(format_stats(joint_names, rows))


def save_plot(path, joint_names, rows):
    times = [row[0] for row in rows]
    fig, ax = plt.subplots(figsize=(8, 4.5))
    try:
        for i, name in enumerate(joint_names):
            values = [row[i + 1] for row in rows]
            ax.plot(times, values, marker='.', markersize=3, label=name)
        ax.set_title('Joint States')
        ax.set_xlabel('Time [s]')
        ax.set_ylabel('Joint Angle [rad]')
        ax.grid(True)
        ax.legend(loc='upper right')
        fig.tight_layout()
        fig.savefig(path, dpi=100)
    finally:
        plt.close(fig)
