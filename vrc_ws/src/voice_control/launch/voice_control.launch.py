#!/usr/bin/env python3
"""
Launch file for voice control system
Starts Gazebo, TurtleBot3, and voice control nodes.

Author: VRC Group 2
Date: February 2026
"""

from launch import LaunchDescription
from launch.actions import IncludeLaunchDescription
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import PathJoinSubstitution
from launch_ros.actions import Node
from launch_ros.substitutions import FindPackageShare


def generate_launch_description():
    # Path to TurtleBot3 Gazebo launch file
    turtlebot3_gazebo = PathJoinSubstitution([
        FindPackageShare('turtlebot3_gazebo'),
        'launch',
        'empty_world.launch.py'
    ])
    
    return LaunchDescription([
        # Launch TurtleBot3 in Gazebo
        IncludeLaunchDescription(
            PythonLaunchDescriptionSource(turtlebot3_gazebo)
        ),
        
        # Launch simple voice control node
        Node(
            package='voice_control',
            executable='simple_voice_control',
            name='simple_voice_control',
            output='screen',
            parameters=[{
                'linear_speed': 0.2,
                'angular_speed': 0.5,
            }]
        ),
    ])