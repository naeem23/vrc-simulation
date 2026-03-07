from setuptools import setup
import os
from glob import glob

package_name = 'noise_simulator'

setup(
    name=package_name,
    version='0.1.0',
    packages=[package_name],
    data_files=[
        ('share/ament_index/resource_index/packages',
            ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='Ahad, Naeem',
    maintainer_email='abdul.ahad@stud.fra-uas.de',
    description='Noise simulation for robust voice recognition testing',
    license='MIT',
    tests_require=['pytest'],
    entry_points={
        'console_scripts': [
            'generate_noise_samples = noise_simulator.generate_noise_samples:main',
            'mix_audio_with_noise = noise_simulator.mix_audio_with_noise:main',
            'batch_test_asr = noise_simulator.batch_test_asr:main',
            'batch_enhance_and_test = noise_simulator.batch_enhance_and_test:main',
        ],
    },
)