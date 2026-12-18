# SPDX-FileCopyrightText: 2026 Akira Niitsuma
# SPDX-License-Identifier: MIT

import os
import signal
import subprocess
import time

from joint_state_recorder import joint_data
import pytest
import rclpy
from sensor_msgs.msg import JointState
from std_srvs.srv import Trigger

EXAMPLE_CSV = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), '..', 'examples', 'sample_joint_states.csv')
PNG_SIGNATURE = b'\x89PNG\r\n\x1a\n'


@pytest.fixture
def node():
    rclpy.init()
    test_node = rclpy.create_node('test_nodes')
    yield test_node
    test_node.destroy_node()
    rclpy.shutdown()


def start_node(executable, params, log_path):
    command = ['ros2', 'run', 'joint_state_recorder', executable, '--ros-args']
    for key, value in params.items():
        command += ['-p', f'{key}:={value}']
    with open(log_path, 'w') as log_file:
        # 子プロセスごとSIGINTで止める用
        process = subprocess.Popen(
            command, stdout=log_file, stderr=subprocess.STDOUT, start_new_session=True)
    return process


def stop_node(process):
    if process.poll() is None:
        try:
            os.killpg(process.pid, signal.SIGINT)
        except ProcessLookupError:
            pass
    try:
        process.wait(timeout=15.0)
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL)
        process.wait()
        pytest.fail('the node did not stop with SIGINT')


def wait_exit(process, timeout=30.0):
    try:
        return process.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        stop_node(process)
        pytest.fail('the node did not exit')


def spin_for(node, seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        rclpy.spin_once(node, timeout_sec=0.01)


def wait_until(node, condition, timeout=30.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if condition():
            return True
        rclpy.spin_once(node, timeout_sec=0.05)
    return False


def call(node, client):
    assert client.wait_for_service(timeout_sec=30.0), f'{client.srv_name} is not available'
    future = client.call_async(Trigger.Request())
    rclpy.spin_until_future_complete(node, future, timeout_sec=10.0)
    assert future.done(), f'{client.srv_name} did not respond'
    return future.result()


def make_msg(names, positions, sec=0):
    msg = JointState()
    msg.header.stamp.sec = sec
    msg.name = names
    msg.position = positions
    return msg


def assert_no_traceback(log_path):
    text = log_path.read_text(encoding='utf-8')
    assert 'Traceback' not in text, text


def test_recorder_services_and_output_files(node, tmp_path):
    log_path = tmp_path / 'recorder.log'
    recorder = start_node(
        'recorder', {'output_dir': tmp_path, 'topic_name': '/test_record'}, log_path)
    try:
        start = node.create_client(Trigger, '/recorder/start')
        stop = node.create_client(Trigger, '/recorder/stop')

        response = call(node, stop)
        assert not response.success
        assert 'not recording' in response.message

        assert call(node, start).success
        response = call(node, start)
        assert not response.success
        assert 'already recording' in response.message

        publisher = node.create_publisher(JointState, '/test_record', 100)
        assert wait_until(node, lambda: publisher.get_subscription_count() > 0)
        messages = [
            make_msg(['a', 'b'], [0.1, 0.2]),
            make_msg(['a', 'b'], [0.2, 0.3]),
            make_msg([], []),
            make_msg(['a', 'b'], [0.5]),
            make_msg(['a', 'b'], [float('nan'), 0.5]),
            make_msg(['a', 'b'], [float('inf'), 0.5]),
            make_msg(['a', 'c'], [0.5, 0.5]),
            make_msg(['a', 'b'], [9.0, 9.0], sec=1),
            make_msg(['b', 'a'], [0.4, 0.3]),
            make_msg(['a', 'b'], [0.4, 0.5]),
        ]
        for msg in messages:
            publisher.publish(msg)
            spin_for(node, 0.05)
        spin_for(node, 1.0)

        response = call(node, stop)
        assert response.success, response.message
        assert 'skipped 6 messages' in response.message

        csv_files = list(tmp_path.glob('joint_states_*.csv'))
        assert len(csv_files) == 1
        stem = str(csv_files[0])[:-len('.csv')]
        joint_names, rows = joint_data.read_csv(stem + '.csv')
        assert joint_names == ['a', 'b']
        assert [row[1:] for row in rows] == [[0.1, 0.2], [0.2, 0.3], [0.3, 0.4], [0.4, 0.5]]
        assert rows[0][0] == 0.0
        with open(stem + '.png', 'rb') as f:
            assert f.read(8) == PNG_SIGNATURE
        with open(stem + '.txt', encoding='utf-8') as f:
            text = f.read()
        assert 'samples: 4' in text
        assert 'a: 0.100000, 0.400000, 0.250000' in text
        assert 'b: 0.200000, 0.500000, 0.350000' in text

        assert not call(node, stop).success
        assert call(node, start).success
        response = call(node, stop)
        assert not response.success
        assert 'no valid messages' in response.message
    finally:
        stop_node(recorder)
    assert_no_traceback(log_path)


def test_recorder_rejects_bad_output_dir(node, tmp_path):
    log_path = tmp_path / 'recorder_bad_dir.log'
    missing = tmp_path / 'no_such_dir'
    recorder = start_node('recorder', {'output_dir': missing}, log_path)
    try:
        start = node.create_client(Trigger, '/recorder/start')
        response = call(node, start)
        assert not response.success
        assert 'not a directory' in response.message
    finally:
        stop_node(recorder)
    assert_no_traceback(log_path)


def test_player_publishes_sample_csv(node, tmp_path):
    expected_names, expected_rows = joint_data.read_csv(EXAMPLE_CSV)
    received = []

    def on_msg(msg):
        received.append((list(msg.name), list(msg.position)))

    node.create_subscription(JointState, '/test_play', on_msg, 100)
    log_path = tmp_path / 'player.log'
    player = start_node(
        'player',
        {'csv_path': EXAMPLE_CSV, 'speed': 5.0, 'loop': 'false', 'topic_name': '/test_play'},
        log_path,
    )
    try:
        assert wait_until(node, lambda: len(received) >= len(expected_rows), timeout=15.0)
        rc = wait_exit(player, timeout=15.0)
        assert rc == 0
    finally:
        stop_node(player)

    assert len(received) == len(expected_rows)
    for (names, pos), row in zip(received, expected_rows):
        assert names == expected_names
        assert pos == pytest.approx(row[1:])
    assert_no_traceback(log_path)


def test_player_loop_and_sigint(node, tmp_path):
    _, expected_rows = joint_data.read_csv(EXAMPLE_CSV)
    received = []
    node.create_subscription(JointState, '/test_loop', lambda msg: received.append(msg), 100)

    log_path = tmp_path / 'player_loop.log'
    player = start_node(
        'player',
        {'csv_path': EXAMPLE_CSV, 'speed': 10.0, 'loop': 'true', 'topic_name': '/test_loop'},
        log_path,
    )
    try:
        assert wait_until(node, lambda: len(received) > len(expected_rows), timeout=15.0)
    finally:
        stop_node(player)
    assert_no_traceback(log_path)


@pytest.mark.parametrize('params', [
    {},
    {'csv_path': '/no/such/file.csv'},
    {'csv_path': EXAMPLE_CSV, 'speed': 0.0},
    {'csv_path': EXAMPLE_CSV, 'speed': -1.0},
    {'csv_path': EXAMPLE_CSV, 'loop': 'not_a_bool'},
])
def test_player_exits_cleanly_on_bad_params(tmp_path, params):
    log_path = tmp_path / 'player_bad.log'
    player = start_node('player', params, log_path)
    rc = wait_exit(player, timeout=15.0)
    assert rc != 0
    assert_no_traceback(log_path)
