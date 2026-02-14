#!/usr/bin/env python3
"""
Launch file for AIRHOUND tracking node.

Subscribes to /detections and /camera/camera_info
Publishes /yaw_command for offboard control
"""

from launch import LaunchDescription
from launch_ros.actions import Node
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration


def generate_launch_description():
    # Declare launch arguments
    max_rate_arg = DeclareLaunchArgument(
        'max_rate',
        default_value='1.0',
        description='Maximum yaw rate command (rad/s)'
    )
    
    deadband_arg = DeclareLaunchArgument(
        'deadband',
        default_value='0.01',
        description='Deadband threshold to avoid jitter (rad)'
    )

    # Kalman filter parameters
    process_noise_pos_arg = DeclareLaunchArgument(
        'process_noise_pos', default_value='0.1',
        description='Position process noise'
    )
    process_noise_vel_arg = DeclareLaunchArgument(
        'process_noise_vel', default_value='1.0',
        description='Velocity process noise'
    )
    measurement_noise_arg = DeclareLaunchArgument(
        'measurement_noise', default_value='0.05',
        description='Measurement noise'
    )

    # Tracking node
    tracking_node = Node(
        package='tracking_geometry',
        executable='tracking_node',
        name='tracking_node',
        output='screen',
        parameters=[{
            'max_rate': LaunchConfiguration('max_rate'),
            'deadband': LaunchConfiguration('deadband'),
        }],
        remappings=[
            ('/detections', '/detections'),
            ('/camera/camera_info', '/camera/camera_info'),
            ('/yaw_command', '/yaw_command'),
        ]
    )

    # Kalman filter node
    kalman_node = Node(
        package='tracking_geometry',
        executable='kalman_node',
        name='kalman_filter_node',
        output='screen',
        parameters=[{
            'process_noise_pos': LaunchConfiguration('process_noise_pos'),
            'process_noise_vel': LaunchConfiguration('process_noise_vel'),
            'measurement_noise': LaunchConfiguration('measurement_noise'),
        }],
    )

    return LaunchDescription([
        max_rate_arg,
        deadband_arg,
        process_noise_pos_arg,
        process_noise_vel_arg,
        measurement_noise_arg,
        tracking_node,
        kalman_node,
    ])
