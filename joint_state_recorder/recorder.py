# SPDX-FileCopyrightText: 2026 Akira Niitsuma
# SPDX-License-Identifier: MIT

import datetime
import os

from joint_state_recorder import joint_data
from rcl_interfaces.msg import ParameterDescriptor
import rclpy
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from sensor_msgs.msg import JointState
from std_srvs.srv import Trigger


class Recorder(Node):

    def __init__(self):
        super().__init__('recorder')
        any_type = ParameterDescriptor(dynamic_typing=True)
        self.declare_parameter('output_dir', '.', any_type)
        self.declare_parameter('topic_name', '/joint_states', any_type)
        self.subscription = None
        self.recording = False
        self.reset()

    def reset(self):
        self.joint_names = []
        self.rows = []
        self.start_ns = None
        self.skipped = 0

    def setup(self):
        topic_name = self.get_parameter('topic_name').value
        if not isinstance(topic_name, str) or not topic_name:
            return f'topic_name must be a non-empty string (got {topic_name!r})'
        try:
            self.subscription = self.create_subscription(
                JointState, topic_name, self.on_joint_state, 100)
        except Exception as e:
            return f'cannot subscribe to {topic_name!r}: {e}'
        self.create_service(Trigger, '~/start', self.on_start)
        self.create_service(Trigger, '~/stop', self.on_stop)
        self.get_logger().info(
            f'subscribing {self.subscription.topic_name}, call ~/start to begin recording')
        return ''

    def skip(self, reason):
        self.skipped += 1
        self.get_logger().warning(f'skipped a message: {reason}', throttle_duration_sec=5.0)

    def on_joint_state(self, msg):
        if not self.recording:
            return
        values, error = joint_data.parse_joint_state(msg.name, msg.position)
        if error:
            self.skip(error)
            return
        if not self.joint_names:
            self.joint_names = list(values)
        elif set(values) != set(self.joint_names):
            self.skip(f'joint names changed to {list(values)}')
            return

        stamp_ns = msg.header.stamp.sec * 10 ** 9 + msg.header.stamp.nanosec
        # stamp=0なら受信時刻で代用
        if stamp_ns == 0:
            stamp_ns = self.get_clock().now().nanoseconds
        if self.start_ns is None:
            self.start_ns = stamp_ns
        elapsed = (stamp_ns - self.start_ns) / 1e9
        if self.rows and elapsed < self.rows[-1][0]:
            self.skip('time went backwards')
            return
        self.rows.append([elapsed] + [values[name] for name in self.joint_names])

    def on_start(self, request, response):
        response.success = False
        if self.recording:
            response.message = 'already recording (call ~/stop first)'
            return response
        error = joint_data.check_output_dir(self.get_parameter('output_dir').value)
        if error:
            response.message = error
            return response
        self.reset()
        self.recording = True
        response.success = True
        response.message = f'started recording {self.subscription.topic_name}'
        self.get_logger().info(response.message)
        return response

    def on_stop(self, request, response):
        response.success = False
        if not self.recording:
            response.message = 'not recording (call ~/start first)'
            return response
        if not self.rows:
            self.recording = False
            response.message = (
                f'no valid messages were received (skipped {self.skipped}), '
                'nothing was saved')
            return response

        output_dir = self.get_parameter('output_dir').value
        error = joint_data.check_output_dir(output_dir)
        if error:
            response.message = f'{error} (still recording)'
            return response
        output_dir = os.path.abspath(os.path.expanduser(output_dir))
        stem = joint_data.make_output_stem(output_dir, datetime.datetime.now())
        try:
            joint_data.write_csv(stem + '.csv', self.joint_names, self.rows)
            joint_data.write_stats(stem + '.txt', self.joint_names, self.rows)
        except OSError as e:
            response.message = f'cannot write files: {e} (still recording)'
            return response

        self.recording = False
        try:
            joint_data.save_plot(stem + '.png', self.joint_names, self.rows)
        except Exception as e:
            response.message = f'saved CSV and TXT, but cannot draw {stem}.png: {e}'
            return response
        response.success = True
        response.message = (
            f'saved {len(self.rows)} samples to {stem}.csv, {stem}.png, {stem}.txt '
            f'(skipped {self.skipped} messages)')
        self.get_logger().info(response.message)
        return response


def main(args=None):
    exit_code = 0
    node = None
    try:
        rclpy.init(args=args)
        node = Recorder()
        error = node.setup()
        if error:
            node.get_logger().error(error)
            exit_code = 1
        else:
            rclpy.spin(node)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        if node is not None:
            node.destroy_node()
        rclpy.try_shutdown()
    return exit_code
