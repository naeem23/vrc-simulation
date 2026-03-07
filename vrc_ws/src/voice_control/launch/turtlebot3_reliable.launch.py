"""
Reliable TurtleBot3 Gazebo Launch
Adds delays to ensure Gazebo is ready before spawning robot.

Author: VRC Group 2
Date: February 2026
"""

import os
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, ExecuteProcess, TimerAction
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def generate_launch_description():
    # Get model path
    turtlebot3_model = os.environ.get('TURTLEBOT3_MODEL', 'burger')
    model_folder = f'turtlebot3_{turtlebot3_model}'
    model_path = os.path.join(
        '/opt/ros/humble/share/turtlebot3_gazebo/models',
        model_folder,
        'model.sdf'
    )
    
    # Gazebo world path
    world_path = os.path.join(
        '/opt/ros/humble/share/turtlebot3_gazebo/worlds',
        'empty_world.world'
    )
    
    return LaunchDescription([
        # Declare arguments
        DeclareLaunchArgument(
            'use_sim_time',
            default_value='true',
            description='Use simulation time'
        ),
        
        # Start Gazebo server
        ExecuteProcess(
            cmd=['gzserver', '--verbose', world_path, '-s', 'libgazebo_ros_init.so'],
            output='screen',
        ),
        
        # Start Gazebo client (GUI) - delayed 3 seconds
        TimerAction(
            period=3.0,
            actions=[
                ExecuteProcess(
                    cmd=['gzclient'],
                    output='screen',
                )
            ]
        ),
        
        # Spawn robot - delayed 5 seconds to ensure Gazebo is ready
        TimerAction(
            period=5.0,
            actions=[
                Node(
                    package='gazebo_ros',
                    executable='spawn_entity.py',
                    arguments=[
                        '-entity', 'turtlebot3_burger',
                        '-file', model_path,
                        '-x', '0.0',
                        '-y', '0.0',
                        '-z', '0.01'
                    ],
                    output='screen',
                )
            ]
        ),
        
        # Robot state publisher - delayed 6 seconds
        TimerAction(
            period=6.0,
            actions=[
                Node(
                    package='robot_state_publisher',
                    executable='robot_state_publisher',
                    output='screen',
                    parameters=[{
                        'use_sim_time': LaunchConfiguration('use_sim_time'),
                    }],
                )
            ]
        ),
    ])