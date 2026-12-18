# SPDX-FileCopyrightText: 2026 Akira Niitsuma
# SPDX-License-Identifier: MIT

from setuptools import find_packages, setup

package_name = 'joint_state_recorder'

setup(
    name=package_name,
    version='0.0.1',
    packages=find_packages(exclude=['test']),
    data_files=[
        ('share/ament_index/resource_index/packages', ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
        ('share/' + package_name + '/examples', ['examples/sample_joint_states.csv']),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='Akira Niitsuma',
    maintainer_email='s25c1078gq@chibatech.ac.jp',
    description=('Record sensor_msgs/JointState to CSV, PNG and TXT, '
                 'and replay the CSV with speed and loop options'),
    license='MIT',
    extras_require={
        'test': [
            'pytest',
        ],
    },
    entry_points={
        'console_scripts': [
            'recorder = joint_state_recorder.recorder:main',
            'player = joint_state_recorder.player:main',
        ],
    },
)
