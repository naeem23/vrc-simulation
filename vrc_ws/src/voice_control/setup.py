from setuptools import setup
import os
from glob import glob

package_name = 'voice_control'

setup(
    name=package_name,
    version='0.1.0',
    packages=[package_name],
    data_files=[
        ('share/ament_index/resource_index/packages',
            ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
        (os.path.join('share', package_name, 'launch'), glob('launch/*.py')),
        (os.path.join('share', package_name, 'config'), glob('config/*.yaml')),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='Ahad, Naeem',
    maintainer_email='abdul.ahad@stud.fra-uas.de, m.naeem@stud.fra-uas.de',
    description='Voice command recognition for robot control',
    license='MIT',
    tests_require=['pytest'],
    entry_points={
        'console_scripts': [
            'vosk_recognizer = voice_control.vosk_recognizer:main',
            'command_interpreter = voice_control.command_interpreter:main',
            'simple_voice_control = voice_control.simple_voice_control:main',
            'audio_file_processor  = voice_control.audio_file_processor:main',
            'vrc_simulation_driver = voice_control.vrc_simulation_driver:main',
        ],
    },
)