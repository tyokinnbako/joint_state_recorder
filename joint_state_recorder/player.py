# SPDX-FileCopyrightText: 2026 Akira Niitsuma
# SPDX-License-Identifier: MIT

import os
import time

from joint_state_recorder import joint_data
from rcl_interfaces.msg import ParameterDescriptor
import rclpy
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from sensor_msgs.msg import JointState

SUBSCRIBER_WAIT_SEC = 2.0
END_WAIT_SEC = 0.5


class Player(Node):

    def __init__(self):
        super().__init__('player')
        any_type = ParameterDescriptor(dynamic_typing=True)
        self.declare_parameter('csv_path', '', any_type)
        self.declare_parameter('speed', 1.0, any_type)
        self.declare_parameter('loop', False, any_type)
        self.declare_parameter('topic_name', '/joint_states', any_type)
        self.publisher = None
        self.joint_names = []
        self.rows = []
        self.speed = 1.0
        self.loop = False
        self.index = 0
        self.wait_start = None
        self.play_start = None
        self.end_time = None
        self.finished = False

    def setup(self):
        csv_path = self.get_parameter('csv_path').value
        speed = self.get_parameter('speed').value
        loop = self.get_parameter('loop').value
        topic_name = self.get_parameter('topic_name').value

        if not joint_data.is_valid_speed(speed):
            return f'speed must be a finite number greater than 0 (got {speed!r})'
        if not isinstance(loop, bool):
            return f'loop must be true or false (got {loop!r})'
        if not isinstance(topic_name, str) or not topic_name:
            return f'topic_name must be a non-empty string (got {topic_name!r})'
        if not isinstance(csv_path, str) or not csv_path:
            return 'csv_path is not set (use --ros-args -p csv_path:=<file>)'
        try:
            self.joint_names, self.rows = joint_data.read_csv(os.path.expanduser(csv_path))
        except ValueError as e:
            return str(e)
        try:
            self.publisher = self.create_publisher(JointState, topic_name, 100)
        except Exception as e:
            return f'cannot publish to {topic_name!r}: {e}'

        self.speed = float(speed)
        self.loop = loop
        self.wait_start = time.monotonic()
        self.create_timer(0.01, self.on_timer)
        duration = self.rows[-1][0] - self.rows[0][0]
        self.get_logger().info(
            f'loaded {len(self.rows)} rows ({len(self.joint_names)} joints, '
            f'{duration:.3f} s) from {csv_path}')
        return ''

    def on_timer(self):
        now = time.monotonic()
        if self.play_start is None:
            # 起動直後は先頭が落ちるので少し待つ
            no_subscriber = self.publisher.get_subscription_count() == 0
            if no_subscriber and now - self.wait_start < SUBSCRIBER_WAIT_SEC:
                return
            self.play_start = now
            self.get_logger().info(
                f'start playback on {self.publisher.topic_name} (speed {self.speed})')

        if self.index >= len(self.rows):
            if self.loop:
                self.index = 0
                self.play_start = now
            else:
                if self.end_time is None:
                    self.end_time = now
                    self.get_logger().info('finished playback')
                elif now - self.end_time >= END_WAIT_SEC:
                    self.finished = True
                return

        elapsed = (now - self.play_start) * self.speed
        first_time = self.rows[0][0]
        while self.index < len(self.rows) and self.rows[self.index][0] - first_time <= elapsed:
            self.publish_row(self.rows[self.index])
            self.index += 1

    def publish_row(self, row):
        msg = JointState()
        msg.header.stamp = self.get_clock().now().to_msg()
        msg.name = list(self.joint_names)
        msg.position = row[1:]
        self.publisher.publish(msg)


def main(args=None):
    exit_code = 0
    node = None
    try:
        rclpy.init(args=args)
        node = Player()
        error = node.setup()
        if error:
            node.get_logger().error(error)
            exit_code = 1
        else:
            while rclpy.ok() and not node.finished:
                rclpy.spin_once(node, timeout_sec=0.1)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        if node is not None:
            node.destroy_node()
        rclpy.try_shutdown()
    return exit_code
