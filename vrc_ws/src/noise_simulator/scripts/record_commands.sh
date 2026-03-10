#!/bin/bash
# Record Clean Voice Commands
# Use this script on your Windows machine to record clean samples

echo "========================================"
echo "Voice Command Recorder"
echo "========================================"
echo ""
echo "This script helps you record clean voice commands."
echo "You'll record each command 3 times for testing."
echo ""
echo "Commands to record:"
echo "  --- Basic movement ---"
echo "  - forward"
echo "  - backward"
echo "  - left / turn left"
echo "  - right / turn right"
echo "  - stop"
echo "  --- New: turns ---"
echo "  - turn around"
echo "  --- New: waypoint destinations ---"
echo "  - go to kitchen"
echo "  - go to room"
echo "  - go to door"
echo "  - go to table"
echo "  - go to charging station"
echo ""
echo "Recording settings:"
echo "  - Format: WAV"
echo "  - Sample rate: 16000 Hz"
echo "  - Channels: Mono (1)"
echo "  - Duration: 2-3 seconds each"
echo ""
read -p "Press Enter to start recording..."

# Commands to record
commands=(
    # basic movement
    "forward" "backward" "left" "right" "stop"
    # turn variants
    "turn left" "turn right" "turn around"
    # waypoint destinations
    "go to kitchen" "go to room" "go to door"
    "go to table" "go to charging station"
)
output_dir="clean_commands"

mkdir -p "$output_dir"

for cmd in "${commands[@]}"; do
    echo ""
    echo "========================================" 
    echo "Recording: $cmd"
    echo "========================================"
    
    for i in 1 2 3; do
        output_file="$output_dir/${cmd}_${i}.wav"
        
        echo ""
        echo "Take $i/3 for '$cmd'"
        echo "Speak clearly when recording starts..."
        sleep 2
        echo "🔴 RECORDING... (say: '$cmd')"
        
        # Record using sox (if available)
        if command -v sox &> /dev/null; then
            sox -d -r 16000 -c 1 -b 16 "$output_file" trim 0 2
        else
            # Record using arecord (Linux)
            if command -v arecord &> /dev/null; then
                arecord -f S16_LE -r 16000 -c 1 -d 2 "$output_file"
            else
                echo "ERROR: Neither sox nor arecord found!"
                echo "Please install sox: sudo apt-get install sox"
                exit 1
            fi
        fi
        
        echo "✓ Saved: $output_file"
        
        # Play back
        echo "Playing back..."
        if command -v aplay &> /dev/null; then
            aplay "$output_file"
        elif command -v play &> /dev/null; then
            play "$output_file"
        fi
        
        # Ask if satisfied
        read -p "Keep this recording? (y/n): " keep
        if [[ $keep != "y" ]]; then
            echo "Recording again..."
            ((i--))
        fi
    done
done

echo ""
echo "========================================"
echo "✓ Recording complete!"
echo "========================================"
echo ""
echo "Clean command files saved in: $output_dir/"
echo ""
echo "Next steps:"
echo "1. Copy these files to container:"
echo "   docker cp $output_dir vrc_robot_sim:/root/clean_commands/"
echo ""
echo "2. Generate noise samples (in container):"
echo "   ros2 run noise_simulator generate_noise_samples"
echo ""
echo "3. Mix clean + noise (in container):"
echo "   ros2 run noise_simulator mix_audio_with_noise \\"
echo "     --clean-dir /root/clean_commands \\"
echo "     --noise-dir /root/noise_data \\"
echo "     --output-dir /root/test_data"
echo ""
echo "4. Update your test manifest JSON to add entries for the new commands:"
echo "   e.g. { \"audio_path\": \"/root/test_data/go to kitchen_1_office_snr20db.wav\","
echo "           \"ground_truth\": \"go to kitchen\","
echo "           \"noise_type\": \"office\", \"snr_db\": 20 }"
echo ""