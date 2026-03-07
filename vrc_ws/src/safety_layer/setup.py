from setuptools import setup
import os
from glob import glob

package_name = 'safety_layer'

setup(
    name=package_name,
    version='0.1.0',
    packages=[package_name],
    data_files=[
        ('share/ament_index/resource_index/packages',
            ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
        # Install config files
        (os.path.join('share', package_name, 'config'),
            glob('config/*.yaml')),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='VRC Group 2',
    maintainer_email='m.naeem@stud.fra-uas.de',
    description='Phase 5: Safety-aware voice command interpreter',
    license='MIT',
    tests_require=['pytest'],
    entry_points={
        'console_scripts': [
            # Three main ROS 2 nodes
            'confidence_checker   = safety_layer.confidence_checker:main',
            'safety_monitor       = safety_layer.safety_monitor:main',
            'command_validator    = safety_layer.command_validator:main',
            # Evaluation script (no ROS required)
            'evaluate_safety_layer = safety_layer.evaluate_safety_layer:main',
        ],
    },
)