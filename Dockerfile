# ROS 2 Humble with Gazebo for Voice-Controlled Robot Project
FROM osrf/ros:humble-desktop-full

# Set environment variables
ENV DEBIAN_FRONTEND=noninteractive
ENV TURTLEBOT3_MODEL=burger

# Install essential packages
RUN apt-get update && apt-get install -y \
    python3-pip \
    python3-colcon-common-extensions \
    ros-humble-gazebo-ros-pkgs \
    ros-humble-turtlebot3 \
    ros-humble-turtlebot3-simulations \
    ros-humble-turtlebot3-gazebo \
    ros-humble-navigation2 \
    ros-humble-nav2-bringup \
    nano \
    vim \
    git \
    wget \
    curl \
    unzip \
    pulseaudio \
    alsa-utils \
    portaudio19-dev \
    python3-pyaudio \
    ffmpeg \
    sox \
    libsox-fmt-all \
    && rm -rf /var/lib/apt/lists/*

# Install Python packages for voice recognition
RUN pip3 install --no-cache-dir \
    vosk==0.3.45 \
    sounddevice==0.4.6 \
    numpy \
    scipy \
    pydub

# Create workspace
RUN mkdir -p /root/vrc_ws/src

# Download Vosk language model (small English model)
RUN mkdir -p /root/vosk-models && \
    cd /root/vosk-models && \
    wget --progress=dot:mega https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip && \
    unzip -q vosk-model-small-en-us-0.15.zip && \
    rm vosk-model-small-en-us-0.15.zip && \
    echo "Vosk model downloaded successfully"

# Set working directory
WORKDIR /root/vrc_ws

# Source ROS 2 setup in bashrc
RUN echo "source /opt/ros/humble/setup.bash" >> /root/.bashrc
RUN echo "export TURTLEBOT3_MODEL=burger" >> /root/.bashrc
RUN echo "export GAZEBO_MODEL_PATH=/opt/ros/humble/share/turtlebot3_gazebo/models" >> /root/.bashrc

# Entry point
CMD ["/bin/bash"]