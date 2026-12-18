# SPDX-FileCopyrightText: 2026 Akira Niitsuma
# SPDX-License-Identifier: MIT

import datetime
import math
import os

from joint_state_recorder import joint_data
import pytest

EXAMPLE_CSV = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), '..', 'examples', 'sample_joint_states.csv')
PNG_SIGNATURE = b'\x89PNG\r\n\x1a\n'


def write_text(tmp_path, text):
    path = tmp_path / 'input.csv'
    path.write_text(text, encoding='utf-8')
    return str(path)


def test_write_and_read_csv(tmp_path):
    path = str(tmp_path / 'out.csv')
    rows = [[0.0, 0.1, -1e-10], [0.5, 123456.789, 3.0]]
    joint_data.write_csv(path, ['a', 'b'], rows)
    assert joint_data.read_csv(path) == (['a', 'b'], rows)


def test_read_csv_skips_blank_lines_and_bom(tmp_path):
    path = write_text(tmp_path, '\ufefftime,a\n0.0,1.0\n\n0.1,2.0\n')
    assert joint_data.read_csv(path) == (['a'], [[0.0, 1.0], [0.1, 2.0]])


def test_read_csv_allows_same_time(tmp_path):
    path = write_text(tmp_path, 'time,a\n0.0,1.0\n0.0,2.0\n')
    assert joint_data.read_csv(path) == (['a'], [[0.0, 1.0], [0.0, 2.0]])


@pytest.mark.parametrize('text', [
    '',
    '\n\n',
    'time,a\n',
    'time\n0.0\n',
    't,a\n0.0,1.0\n',
    'time,a,a\n0.0,1.0,2.0\n',
    'time,a,\n0.0,1.0,2.0\n',
    'time,a,b\n0.0,1.0\n',
    'time,a,b\n0.0,1.0,2.0,3.0\n',
    'time,a\n0.0,abc\n',
    'time,a\n0.0,\n',
    'time,a\n0.0,nan\n',
    'time,a\n0.0,inf\n',
    'time,a\n0.0,1e999\n',
    'time,a\n0.0,' + '9' * 5000 + '\n',
    'time,a\n0.0,1.0\n0.5,1.0\n0.4,1.0\n',
])
def test_read_csv_rejects_bad_files(tmp_path, text):
    path = write_text(tmp_path, text)
    with pytest.raises(ValueError):
        joint_data.read_csv(path)


def test_read_csv_rejects_missing_file(tmp_path):
    with pytest.raises(ValueError):
        joint_data.read_csv(str(tmp_path / 'missing.csv'))


def test_read_csv_rejects_directory(tmp_path):
    with pytest.raises(ValueError):
        joint_data.read_csv(str(tmp_path))


def test_read_csv_rejects_binary_file(tmp_path):
    path = tmp_path / 'binary.csv'
    path.write_bytes(b'\xff\xfe\x00\x01')
    with pytest.raises(ValueError):
        joint_data.read_csv(str(path))


@pytest.mark.parametrize('speed', [1.0, 0.5, 2, 100.0])
def test_valid_speed(speed):
    assert joint_data.is_valid_speed(speed)


@pytest.mark.parametrize('speed', [
    0, 0.0, -1.0, math.nan, math.inf, -math.inf, True, False, 'abc', '2.0', None, 10 ** 400,
])
def test_invalid_speed(speed):
    assert not joint_data.is_valid_speed(speed)


def test_parse_joint_state_accepts_valid_message():
    values, error = joint_data.parse_joint_state(['a', 'b'], [0.1, 0.2, 0.3])
    assert error == ''
    assert values == {'a': 0.1, 'b': 0.2}


@pytest.mark.parametrize('names, positions', [
    ([], []),
    (['a', 'b'], [0.1]),
    (['a', ''], [0.1, 0.2]),
    (['a', 'a'], [0.1, 0.2]),
    (['a', 'b'], [0.1, math.nan]),
    (['a', 'b'], [math.inf, 0.2]),
    (['a', 'b'], [0.1, -math.inf]),
])
def test_parse_joint_state_rejects_bad_message(names, positions):
    values, error = joint_data.parse_joint_state(names, positions)
    assert values is None
    assert error != ''


def test_compute_stats():
    stats = joint_data.compute_stats(['a', 'b'], [[0.0, 1.0, 10.0], [2.0, 3.0, -10.0]])
    assert stats == [('a', 1.0, 3.0, 2.0), ('b', -10.0, 10.0, 0.0)]


def test_compute_stats_with_huge_values():
    stats = joint_data.compute_stats(['a'], [[0.0, 1e308], [1.0, 1e308]])
    assert stats[0][3] == pytest.approx(1e308)


def test_format_stats():
    text = joint_data.format_stats(['a', 'b'], [[0.0, 1.0, 10.0], [2.0, 3.0, -10.0]])
    assert 'samples: 2' in text
    assert 'duration [s]: 2.000' in text
    assert 'a: 1.000000, 3.000000, 2.000000' in text
    assert 'b: -10.000000, 10.000000, 0.000000' in text


def test_write_stats(tmp_path):
    path = tmp_path / 'stats.txt'
    joint_data.write_stats(str(path), ['a'], [[0.0, 1.0]])
    assert 'a: 1.000000, 1.000000, 1.000000' in path.read_text()


def test_check_output_dir_accepts_writable_dir(tmp_path):
    assert joint_data.check_output_dir(str(tmp_path)) == ''


def test_check_output_dir_rejects_bad_values(tmp_path):
    a_file = tmp_path / 'a_file'
    a_file.write_text('x')
    assert joint_data.check_output_dir(str(tmp_path / 'missing')) != ''
    assert joint_data.check_output_dir(str(a_file)) != ''
    assert joint_data.check_output_dir('') != ''
    assert joint_data.check_output_dir(123) != ''
    assert joint_data.check_output_dir(None) != ''


def test_make_output_stem_avoids_overwrite(tmp_path):
    now = datetime.datetime(2026, 12, 18, 15, 30, 0)
    first = joint_data.make_output_stem(str(tmp_path), now)
    assert first == str(tmp_path / 'joint_states_20261218_153000')
    open(first + '.csv', 'w').close()
    second = joint_data.make_output_stem(str(tmp_path), now)
    assert second == first + '_2'


@pytest.mark.parametrize('rows', [
    [[0.0, 0.1, 0.2]],
    [[0.0, 0.1, 0.2], [0.1, 0.2, 0.3]],
])
def test_save_plot_writes_png(tmp_path, rows):
    path = tmp_path / 'graph.png'
    joint_data.save_plot(str(path), ['a', 'b'], rows)
    assert path.read_bytes()[:8] == PNG_SIGNATURE


def test_example_csv_is_short_and_in_recorder_format(tmp_path):
    joint_names, rows = joint_data.read_csv(EXAMPLE_CSV)
    assert joint_names == ['joint1', 'joint2', 'joint3']
    assert rows[0][0] == 0.0
    assert rows[-1][0] < 1.0

    path = tmp_path / 'rewritten.csv'
    joint_data.write_csv(str(path), joint_names, rows)
    with open(EXAMPLE_CSV, encoding='utf-8') as f:
        assert path.read_text(encoding='utf-8') == f.read()
