#!/usr/bin/env python3
"""
Convert OV7670 raw data from serial dump to BMP image.
Supports both YUV422 and RGB565 formats.

Usage:
    python convert_image.py <serial_output.txt> [output.bmp] [--format yuv422|rgb565]
    python convert_image.py --serial COM3 [output.bmp] [--format yuv422|rgb565]  # Windows
    python convert_image.py --serial /dev/ttyUSB0 [output.bmp] [--format yuv422|rgb565]  # Linux/Mac

The serial output should contain lines like:
    [00000] = 0x7e068006
    [00001] = 0x7f078007
    ...
"""

import sys
import re
import struct
import os
import serial
import serial.tools.list_ports
from PIL import Image
import time

# Image dimensions (QVGA)
WIDTH = 320
HEIGHT = 240

def yuv422_to_rgb(y, u, v, swap_uv=False, yuv_range='full'):
    """Convert YUV422 pixel to RGB888.
    
    Args:
        y: Luminance (0-255)
        u: Chrominance U (0-255)
        v: Chrominance V (0-255)
        swap_uv: If True, swap U and V before conversion
        yuv_range: 'full' (0-255) or 'limited' (16-235 for Y, 16-240 for UV)
    """
    # YUV to RGB conversion (ITU-R BT.601)
    y = int(y)
    if swap_uv:
        u, v = v, u  # Swap U and V
    
    # Handle different YUV ranges
    if yuv_range == 'limited':
        # Limited range: Y=16-235, UV=16-240, center at 128
        y = int((y - 16) * 255.0 / 219.0)  # Scale Y from 16-235 to 0-255
        u = int(u) - 128  # Center U at 128
        v = int(v) - 128  # Center V at 128
    else:
        # Full range: Y=0-255, UV=0-255, center at 128
        u = int(u) - 128
        v = int(v) - 128
    
    # ITU-R BT.601 conversion
    r = int(y + 1.402 * v)
    g = int(y - 0.344 * u - 0.714 * v)
    b = int(y + 1.772 * u)
    
    # Clamp to 0-255
    r = max(0, min(255, r))
    g = max(0, min(255, g))
    b = max(0, min(255, b))
    
    return (r, g, b)

def rgb565_to_rgb(rgb565_word):
    """Convert RGB565 pixel (16-bit) to RGB888.
    
    Args:
        rgb565_word: 16-bit RGB565 value (0xRRRRRGGG GGGBBBBB)
    
    Returns:
        (r, g, b) tuple with 8-bit values
    """
    # Extract RGB565 components
    r5 = (rgb565_word >> 11) & 0x1F  # 5 bits
    g6 = (rgb565_word >> 5) & 0x3F   # 6 bits
    b5 = (rgb565_word >> 0) & 0x1F   # 5 bits
    
    # Scale to 8-bit
    r = (r5 << 3) | (r5 >> 2)  # Scale 5-bit to 8-bit
    g = (g6 << 2) | (g6 >> 4)  # Scale 6-bit to 8-bit
    b = (b5 << 3) | (b5 >> 2)  # Scale 5-bit to 8-bit
    
    return (r, g, b)

def convert_rgb565_to_image(data_words, byte_order='little'):
    """Convert RGB565 data to RGB image.
    
    Args:
        data_words: List of 32-bit words containing RGB565 data
        byte_order: 'little' or 'big' - how bytes are packed in words
    """
    img = Image.new('RGB', (WIDTH, HEIGHT))
    pixels = img.load()
    
    pixel_idx = 0
    
    for word in data_words:
        if pixel_idx >= WIDTH * HEIGHT:
            break
        
        if byte_order == 'little':
            # Little-endian: word = 0xP1P0 (P0 is lower 16 bits, P1 is upper 16 bits)
            pixel0 = (word >> 0) & 0xFFFF   # Lower 16 bits
            pixel1 = (word >> 16) & 0xFFFF  # Upper 16 bits
        else:
            # Big-endian: word = 0xP0P1
            pixel0 = (word >> 16) & 0xFFFF  # Upper 16 bits
            pixel1 = (word >> 0) & 0xFFFF   # Lower 16 bits
        
        # Convert first pixel
        if pixel_idx < WIDTH * HEIGHT:
            x = pixel_idx % WIDTH
            y = pixel_idx // WIDTH
            if y < HEIGHT:
                rgb = rgb565_to_rgb(pixel0)
                pixels[x, y] = rgb
            pixel_idx += 1
        
        # Convert second pixel
        if pixel_idx < WIDTH * HEIGHT:
            x = pixel_idx % WIDTH
            y = pixel_idx // WIDTH
            if y < HEIGHT:
                rgb = rgb565_to_rgb(pixel1)
                pixels[x, y] = rgb
            pixel_idx += 1
    
    return img

def parse_serial_dump_file(filename):
    """Parse serial dump file and extract hex values."""
    data = []
    pattern = re.compile(r'\[(\d+)\]\s*=\s*0x([0-9a-fA-F]+)')
    
    with open(filename, 'r') as f:
        for line in f:
            match = pattern.search(line)
            if match:
                index = int(match.group(1))
                value = int(match.group(2), 16)
                data.append((index, value))
    
    # Sort by index and extract values
    data.sort(key=lambda x: x[0])
    return [x[1] for x in data]

def read_from_serial(port_name, baudrate=115200, timeout=5):
    """Read serial data and extract hex values.
    
    Returns:
        List of 32-bit words
    """
    pattern = re.compile(r'\[(\d+)\]\s*=\s*0x([0-9a-fA-F]+)')
    expected_words = 38400  # Full frame
    
    print(f"Connecting to {port_name} at {baudrate} baud...")
    try:
        ser = serial.Serial(port_name, baudrate, timeout=timeout)
        print("Connected! Waiting for data...")
        print("(Make sure your device is running and dumping frames)")
        print()
        
        buffer = ""
        data = {}  # Dictionary to store index -> value
        last_index = -1
        start_time = time.time()
        in_dump = False
        
        while True:
            # Read available data
            if ser.in_waiting > 0:
                buffer += ser.read(ser.in_waiting).decode('utf-8', errors='ignore')
                start_time = time.time()  # Reset timeout
            else:
                # Check for timeout
                if time.time() - start_time > timeout:
                    if len(data) == 0:
                        print("ERROR: No data received! Check your serial connection.")
                        ser.close()
                        return []
                    else:
                        print(f"\nTimeout waiting for more data. Got {len(data)} words.")
                        break
            
            # Process complete lines
            while '\n' in buffer or '\r' in buffer:
                line_end = buffer.find('\n')
                if line_end == -1:
                    line_end = buffer.find('\r')
                if line_end == -1:
                    break
                    
                line = buffer[:line_end].strip()
                buffer = buffer[line_end+1:]
                
                if not line:
                    continue
                
                # Check for dump start
                if "Dumping frame" in line:
                    in_dump = True
                    print("Found frame dump start marker...")
                    continue
                
                # Check for dump end
                if "END OF DUMP" in line or "=== END OF DUMP ===" in line:
                    print("Found dump end marker.")
                    break
                
                # Parse hex values
                if in_dump:
                    match = pattern.search(line)
                    if match:
                        index = int(match.group(1))
                        value = int(match.group(2), 16)
                        data[index] = value
                        
                        # Progress indicator
                        if index % 5000 == 0 or index > last_index + 1000:
                            print(f"  Received {len(data)}/{expected_words} words (index: {index})", end='\r')
                            last_index = index
        
        ser.close()
        print()  # New line after progress
        
        if data:
            max_index = max(data.keys())
            result = [data.get(i, 0) for i in range(max_index + 1)]
            print(f"Received {len(result)} words (indices 0-{max_index})")
            return result
        else:
            return []
            
    except serial.SerialException as e:
        print(f"ERROR: Could not open serial port {port_name}")
        print(f"Error: {e}")
        print("\nAvailable ports:")
        ports = serial.tools.list_ports.comports()
        for p in ports:
            print(f"  {p.device} - {p.description}")
        return []
    except KeyboardInterrupt:
        print("\n\nInterrupted by user")
        if 'ser' in locals():
            ser.close()
        return []

def analyze_raw_bytes(data_words, num_samples=20):
    """Analyze raw byte patterns to understand data format."""
    print("\n=== Raw Byte Analysis (first {} words) ===".format(num_samples))
    for i in range(min(num_samples, len(data_words))):
        word = data_words[i]
        byte0 = (word >> 0) & 0xFF
        byte1 = (word >> 8) & 0xFF
        byte2 = (word >> 16) & 0xFF
        byte3 = (word >> 24) & 0xFF
        print(f"Word[{i:05d}]: 0x{word:08x} -> bytes: [{byte0:02x} {byte1:02x} {byte2:02x} {byte3:02x}]")
    
    # Check for patterns - try ALL possible interpretations
    print("\n=== Pattern Analysis (trying all byte orders) ===")
    
    interpretations = [
        ('UYVY', lambda b0,b1,b2,b3: (b1,b3, b0,b2)),  # U,Y,V,Y -> Y values are b1,b3
        ('YUYV', lambda b0,b1,b2,b3: (b0,b2, b1,b3)),  # Y,U,Y,V -> Y values are b0,b2
        ('VYUY', lambda b0,b1,b2,b3: (b1,b3, b2,b0)),  # V,Y,U,Y -> Y values are b1,b3
        ('YVYU', lambda b0,b1,b2,b3: (b0,b2, b3,b1)),  # Y,V,Y,U -> Y values are b0,b2
    ]
    
    for label, extract in interpretations:
        y_values = []
        u_values = []
        v_values = []
        
        for word in data_words[:200]:  # Sample first 200 words
            byte0 = (word >> 0) & 0xFF
            byte1 = (word >> 8) & 0xFF
            byte2 = (word >> 16) & 0xFF
            byte3 = (word >> 24) & 0xFF
            
            y0, y1, u, v = extract(byte0, byte1, byte2, byte3)
            y_values.extend([y0, y1])
            u_values.append(u)
            v_values.append(v)
        
        y_range = max(y_values) - min(y_values)
        u_range = max(u_values) - min(u_values)
        v_range = max(v_values) - min(v_values)
        
        # In YUV, Y should have much larger range than U/V (typically 0-255 vs 0-255 but Y varies more)
        # Also, Y values should be distributed across the full range for a typical image
        y_avg = sum(y_values) / len(y_values) if y_values else 0
        y_std_dev = (sum((y - y_avg)**2 for y in y_values) / len(y_values))**0.5 if y_values else 0
        
        print(f"{label:6s}: Y={min(y_values):3d}-{max(y_values):3d} (span:{y_range:3d}, std:{y_std_dev:5.1f}), "
              f"U={min(u_values):3d}-{max(u_values):3d} (span:{u_range:3d}), "
              f"V={min(v_values):3d}-{max(v_values):3d} (span:{v_range:3d})")
    
    print("(Best format: Y should have largest range and good distribution)")
    print()

def convert_to_image_byte_stream(data_words, format='yuyv', swap_uv=False, yuv_range='full'):
    """Convert YUV422 data treating it as a continuous byte stream.
    This is how most reference implementations handle OV7670 data.
    
    Args:
        data_words: List of 32-bit words containing YUV422 data
        format: 'yuyv' or 'uyvy' - standard YUV422 formats
        swap_uv: If True, swap U and V channels
        yuv_range: 'full' or 'limited'
    """
    # Create RGB image
    img = Image.new('RGB', (WIDTH, HEIGHT))
    pixels = img.load()
    
    # Convert words to byte array (little-endian: byte0 is lowest byte)
    # DCMI packs 4 bytes into a word in the order they arrive from camera
    # For little-endian STM32, first byte received is LSB (byte0)
    byte_array = []
    for word in data_words:
        byte_array.append((word >> 0) & 0xFF)   # byte0 (LSB) - first byte from camera
        byte_array.append((word >> 8) & 0xFF)   # byte1
        byte_array.append((word >> 16) & 0xFF)    # byte2
        byte_array.append((word >> 24) & 0xFF)    # byte3 (MSB) - last byte from camera
    
    pixel_idx = 0
    i = 0
    
    while i < len(byte_array) - 3 and pixel_idx < WIDTH * HEIGHT:
        if format == 'yuyv':
            # YUYV: Y0, U, Y1, V
            y0 = byte_array[i]
            u = byte_array[i + 1]
            y1 = byte_array[i + 2]
            v = byte_array[i + 3]
            i += 4
        elif format == 'uyvy':
            # UYVY: U, Y0, V, Y1
            u = byte_array[i]
            y0 = byte_array[i + 1]
            v = byte_array[i + 2]
            y1 = byte_array[i + 3]
            i += 4
        else:
            break
        
        # Convert first pixel
        if pixel_idx < WIDTH * HEIGHT:
            x = pixel_idx % WIDTH
            y = pixel_idx // WIDTH
            if y < HEIGHT:
                rgb = yuv422_to_rgb(y0, u, v, swap_uv=swap_uv, yuv_range=yuv_range)
                pixels[x, y] = rgb
            pixel_idx += 1
        
        # Convert second pixel (same U, V)
        if pixel_idx < WIDTH * HEIGHT:
            x = pixel_idx % WIDTH
            y = pixel_idx // WIDTH
            if y < HEIGHT:
                rgb = yuv422_to_rgb(y1, u, v, swap_uv=swap_uv, yuv_range=yuv_range)
                pixels[x, y] = rgb
            pixel_idx += 1
    
    return img

def convert_to_image_circuitdigest(data_words):
    """Convert based on CircuitDigest article approach.
    TSLB=0x04 (YLAST), COM13=0x48 (no UVSWAP) = UYVY format.
    But we need to account for how DCMI packs bytes into words.
    
    According to OV7670 datasheet with TSLB bit 2 set:
    - Camera outputs: U0, Y0, V0, Y1 (UYVY format)
    - DCMI packs 4 bytes into a word (little-endian)
    - In memory: byte0=U0, byte1=Y0, byte2=V0, byte3=Y1 (if DCMI packs sequentially)
    - But STM32 is little-endian, so word = 0xY1V0Y0U0 in memory
    """
    img = Image.new('RGB', (WIDTH, HEIGHT))
    pixels = img.load()
    
    pixel_idx = 0
    
    # Try different interpretations based on how DCMI packs the data
    for word in data_words:
        if pixel_idx >= WIDTH * HEIGHT:
            break
            
        # Extract bytes (little-endian order in memory)
        b0 = (word >> 0) & 0xFF   # LSB
        b1 = (word >> 8) & 0xFF
        b2 = (word >> 16) & 0xFF
        b3 = (word >> 24) & 0xFF   # MSB
        
        # Interpretation 1: DCMI packs bytes in order received (U0,Y0,V0,Y1)
        # In little-endian word: b0=U0, b1=Y0, b2=V0, b3=Y1
        u = b0
        y0 = b1
        v = b2
        y1 = b3
        
        # Convert first pixel
        if pixel_idx < WIDTH * HEIGHT:
            x = pixel_idx % WIDTH
            y = pixel_idx // WIDTH
            if y < HEIGHT:
                rgb = yuv422_to_rgb(y0, u, v, swap_uv=False, yuv_range='full')
                pixels[x, y] = rgb
            pixel_idx += 1
        
        # Convert second pixel
        if pixel_idx < WIDTH * HEIGHT:
            x = pixel_idx % WIDTH
            y = pixel_idx // WIDTH
            if y < HEIGHT:
                rgb = yuv422_to_rgb(y1, u, v, swap_uv=False, yuv_range='full')
                pixels[x, y] = rgb
            pixel_idx += 1
    
    return img

def convert_to_image_circuitdigest_reversed(data_words):
    """Alternative: DCMI might pack bytes in reverse order."""
    img = Image.new('RGB', (WIDTH, HEIGHT))
    pixels = img.load()
    
    pixel_idx = 0
    
    for word in data_words:
        if pixel_idx >= WIDTH * HEIGHT:
            break
            
        b0 = (word >> 0) & 0xFF
        b1 = (word >> 8) & 0xFF
        b2 = (word >> 16) & 0xFF
        b3 = (word >> 24) & 0xFF
        
        # Interpretation 2: Bytes might be reversed in word
        # Camera sends U0,Y0,V0,Y1, but DCMI packs as Y1,V0,Y0,U0
        u = b3
        y0 = b2
        v = b1
        y1 = b0
        
        # Convert first pixel
        if pixel_idx < WIDTH * HEIGHT:
            x = pixel_idx % WIDTH
            y = pixel_idx // WIDTH
            if y < HEIGHT:
                rgb = yuv422_to_rgb(y0, u, v, swap_uv=False, yuv_range='full')
                pixels[x, y] = rgb
            pixel_idx += 1
        
        # Convert second pixel
        if pixel_idx < WIDTH * HEIGHT:
            x = pixel_idx % WIDTH
            y = pixel_idx // WIDTH
            if y < HEIGHT:
                rgb = yuv422_to_rgb(y1, u, v, swap_uv=False, yuv_range='full')
                pixels[x, y] = rgb
            pixel_idx += 1
    
    return img

def analyze_and_suggest_format(data_words):
    """Analyze the data and suggest which format is most likely correct."""
    print("\n=== Format Analysis ===")
    
    # For color bars, we expect:
    # - Vertical stripes with consistent U/V within each stripe
    # - Y values should vary but be more consistent within stripes
    # - U and V should have significant variation across the image
    
    best_score = -1
    best_format = None
    best_config = None
    
    formats_to_test = [
        ('uyvy', False, False),
        ('yuyv', False, False),
        ('uvyy', False, False),
        ('uyvy', False, True),
        ('yuyv', False, True),
        ('uvyy', False, True),
    ]
    
    for fmt, swap, rev in formats_to_test:
        # Sample some pixels to analyze
        y_values = []
        u_values = []
        v_values = []
        
        for word_idx in range(min(100, len(data_words))):
            word = data_words[word_idx]
            if rev:
                byte0 = (word >> 24) & 0xFF
                byte1 = (word >> 16) & 0xFF
                byte2 = (word >> 8) & 0xFF
                byte3 = (word >> 0) & 0xFF
            else:
                byte0 = (word >> 0) & 0xFF
                byte1 = (word >> 8) & 0xFF
                byte2 = (word >> 16) & 0xFF
                byte3 = (word >> 24) & 0xFF
            
            if fmt == 'uyvy':
                u, y0, v, y1 = byte0, byte1, byte2, byte3
            elif fmt == 'yuyv':
                y0, u, y1, v = byte0, byte1, byte2, byte3
            elif fmt == 'uvyy':
                u, v, y0, y1 = byte0, byte1, byte2, byte3
            
            if swap:
                u, v = v, u
            
            y_values.extend([y0, y1])
            u_values.append(u)
            v_values.append(v)
        
        # Calculate statistics
        y_range = max(y_values) - min(y_values) if y_values else 0
        u_range = max(u_values) - min(u_values) if u_values else 0
        v_range = max(v_values) - min(v_values) if v_values else 0
        
        # Score: prefer formats where U and V have good range (color bars need this)
        # and Y has reasonable range (not too flat, not too noisy)
        score = u_range + v_range
        if y_range < 50:  # Penalize if Y is too flat
            score *= 0.5
        if y_range > 200:  # Penalize if Y is too noisy
            score *= 0.8
        
        label = fmt.upper()
        if rev:
            label += "_rev"
        if swap:
            label += "_swapped"
        
        print(f"{label:15s}: Y_range={y_range:3d}, U_range={u_range:3d}, V_range={v_range:3d}, score={score:.1f}")
        
        if score > best_score:
            best_score = score
            best_format = fmt
            best_config = (fmt, swap, rev)
    
    if best_config:
        fmt, swap, rev = best_config
        label = fmt.upper()
        if rev:
            label += "_rev"
        if swap:
            label += "_swapped"
        print(f"\n>>> SUGGESTED FORMAT: {label} (score: {best_score:.1f})")
        print(f"    This format shows the best color channel variation.")
    
    return best_config

def create_diagnostic_image(data_words, base_name, ext):
    """Create a diagnostic image showing multiple interpretations side-by-side."""
    # Most likely candidates based on OV7670 config
    candidates = [
        ('UYVY (normal)', 'uyvy', False, False),
        ('UYVY (rev bytes)', 'uyvy', False, True),
        ('YUYV (normal)', 'yuyv', False, False),
        ('YUYV (rev bytes)', 'yuyv', False, True),
        ('UVYY (normal)', 'uvyy', False, False),
        ('UVYY (rev bytes)', 'uvyy', False, True),
        ('UYVY (swapped UV)', 'uyvy', True, False),
        ('YUYV (swapped UV)', 'yuyv', True, False),
    ]
    
    # Create a grid: 2 columns, 4 rows
    cols = 2
    rows = 4
    cell_width = WIDTH // cols
    cell_height = HEIGHT // rows
    
    diag_img = Image.new('RGB', (WIDTH, HEIGHT))
    diag_pixels = diag_img.load()
    
    for idx, (label, fmt, swap, rev) in enumerate(candidates[:8]):  # Max 8
        col = idx % cols
        row = idx // cols
        
        # Convert with this interpretation
        img = convert_to_image(data_words, format=fmt, swap_uv=swap, reverse_bytes=rev, yuv_range='full')
        src_pixels = img.load()
        
        # Copy to diagnostic image (scaled down to fit)
        for y in range(min(cell_height, HEIGHT)):
            for x in range(min(cell_width, WIDTH)):
                src_x = (x * WIDTH) // cell_width
                src_y = (y * HEIGHT) // cell_height
                diag_x = col * cell_width + x
                diag_y = row * cell_height + y
                if diag_x < WIDTH and diag_y < HEIGHT:
                    diag_pixels[diag_x, diag_y] = src_pixels[src_x, src_y]
    
    filename = f"{base_name}_diagnostic.{ext}"
    diag_img.save(filename)
    print(f"Saved: {filename} (side-by-side comparison of top candidates)")

def convert_to_image(data_words, format='uyvy', swap_uv=False, reverse_bytes=False, yuv_range='full', line_offset=0, uv_per_pixel=False, use_line_prev_uv=False):
    """Convert 32-bit words (YUV422) to RGB image.
    
    Args:
        data_words: List of 32-bit words containing YUV422 data
        format: 'uyvy', 'yuyv', 'vyuy', or 'yvyu' - byte order format
        swap_uv: If True, swap U and V channels in RGB conversion
        reverse_bytes: If True, reverse byte order within each word
        yuv_range: 'full' or 'limited' - YUV value range
        line_offset: Skip this many words at start (for line alignment)
        uv_per_pixel: If True, each pixel has its own U/V (not shared)
        use_line_prev_uv: If True, use previous line's last U/V for first word of each line
    """
    # Create RGB image
    img = Image.new('RGB', (WIDTH, HEIGHT))
    pixels = img.load()
    
    pixel_idx = 0
    prev_u = 128  # Default neutral U
    prev_v = 128  # Default neutral V
    words_per_line = WIDTH // 2  # 160 words per line (320 pixels / 2 pixels per word)
    word_list = data_words[line_offset:] if line_offset >= 0 else data_words[:len(data_words)+line_offset]
    
    for word_idx, word in enumerate(word_list):
        # Check if this is the first word of a new line
        is_line_start = (word_idx % words_per_line == 0)
        # Extract bytes from 32-bit word
        # DCMI stores bytes in little-endian format in memory
        # For 8-bit mode with BSM_ALL, bytes are stored sequentially
        # The word 0x12345678 in memory (little-endian) is: 78 56 34 12
        # But when we read it as uint32_t, we get 0x12345678
        # So: byte0 = bits 0-7, byte1 = bits 8-15, byte2 = bits 16-23, byte3 = bits 24-31
        if reverse_bytes:
            # Reverse byte order: 0x12345678 -> 0x78563412
            byte0 = (word >> 24) & 0xFF
            byte1 = (word >> 16) & 0xFF
            byte2 = (word >> 8) & 0xFF
            byte3 = (word >> 0) & 0xFF
        else:
            byte0 = (word >> 0) & 0xFF   # Lowest byte (first captured)
            byte1 = (word >> 8) & 0xFF   # Second byte
            byte2 = (word >> 16) & 0xFF  # Third byte
            byte3 = (word >> 24) & 0xFF  # Highest byte (last captured)
        
        if format == 'uyvy':
            # UYVY format: U0, Y0, V0, Y1
            u0, y0, v0, y1 = byte0, byte1, byte2, byte3
        elif format == 'yuyv':
            # YUYV format: Y0, U0, Y1, V0
            y0, u0, y1, v0 = byte0, byte1, byte2, byte3
        elif format == 'vyuy':
            # VYUY format: V0, Y0, U0, Y1
            v0, y0, u0, y1 = byte0, byte1, byte2, byte3
        elif format == 'yvyu':
            # YVYU format: Y0, V0, Y1, U0
            y0, v0, y1, u0 = byte0, byte1, byte2, byte3
        elif format == 'uvyy':
            # UVYY format: U0, V0, Y0, Y1 (uncommon but possible)
            u0, v0, y0, y1 = byte0, byte1, byte2, byte3
        elif format == 'vuyy':
            # VUYY format: V0, U0, Y0, Y1 (uncommon but possible)
            v0, u0, y0, y1 = byte0, byte1, byte2, byte3
        elif format == 'yuvy':
            # YUVY format: Y0, U0, V0, Y1 (alternative interpretation)
            y0, u0, v0, y1 = byte0, byte1, byte2, byte3
        elif format == 'yvuy':
            # YVUY format: Y0, V0, U0, Y1 (alternative interpretation)
            y0, v0, u0, y1 = byte0, byte1, byte2, byte3
        elif format == 'yyuv':
            # YYUV format: Y0, Y1, U0, V0 (uncommon)
            y0, y1, u0, v0 = byte0, byte1, byte2, byte3
        elif format == 'yyvu':
            # YYVU format: Y0, Y1, V0, U0 (uncommon)
            y0, y1, v0, u0 = byte0, byte1, byte2, byte3
        else:
            # Default to UYVY
            u0, y0, v0, y1 = byte0, byte1, byte2, byte3
        
        # For striped pattern fix: use previous line's U/V for first word of each line
        if use_line_prev_uv and is_line_start and word_idx > 0:
            # Get previous line's last word
            prev_line_last_idx = word_idx - 1
            if prev_line_last_idx >= 0 and prev_line_last_idx < len(word_list):
                prev_word = word_list[prev_line_last_idx]
                prev_byte0 = (prev_word >> 0) & 0xFF
                prev_byte1 = (prev_word >> 8) & 0xFF
                prev_byte2 = (prev_word >> 16) & 0xFF
                prev_byte3 = (prev_word >> 24) & 0xFF
                # Extract U/V from previous word based on format
                if format == 'uvyy':
                    u0, v0 = prev_byte0, prev_byte1
                elif format == 'uyvy':
                    u0, v0 = prev_byte0, prev_byte2
                elif format == 'yuyv':
                    u0, v0 = prev_byte1, prev_byte3
                # Keep Y0, Y1 from current word
                if format == 'uvyy':
                    y0, y1 = byte2, byte3
                elif format == 'uyvy':
                    y0, y1 = byte1, byte3
                elif format == 'yuyv':
                    y0, y1 = byte0, byte2
        
        # Standard YUV 4:2:2: U and V are shared between two Y values
        # Convert first pixel (Y0, U0, V0)
        if pixel_idx < WIDTH * HEIGHT:
            x = pixel_idx % WIDTH
            y = pixel_idx // WIDTH
            if y < HEIGHT:
                rgb = yuv422_to_rgb(y0, u0, v0, swap_uv=swap_uv, yuv_range=yuv_range)
                pixels[x, y] = rgb
            pixel_idx += 1
        
        # Convert second pixel (Y1, U0, V0) - same U and V (YUV 4:2:2)
        if pixel_idx < WIDTH * HEIGHT:
            x = pixel_idx % WIDTH
            y = pixel_idx // WIDTH
            if y < HEIGHT:
                rgb = yuv422_to_rgb(y1, u0, v0, swap_uv=swap_uv, yuv_range=yuv_range)
                pixels[x, y] = rgb
            pixel_idx += 1
    
    return img

def main():
    if len(sys.argv) < 2:
        print("Usage:")
        print("  python convert_image.py <serial_output.txt> [output.bmp] [--format yuv422|rgb565]")
        print("  python convert_image.py --serial COM3 [output.bmp] [--format yuv422|rgb565]  # Windows")
        print("  python convert_image.py --serial /dev/ttyUSB0 [output.bmp] [--format yuv422|rgb565]  # Linux/Mac")
        print()
        print("Available serial ports:")
        ports = serial.tools.list_ports.comports()
        if ports:
            for p in ports:
                print(f"  {p.device} - {p.description}")
        else:
            print("  (none found)")
        sys.exit(1)
    
    # Parse format argument (remove it from sys.argv to simplify parsing)
    format_type = 'yuv422'  # Default
    if '--format' in sys.argv:
        fmt_idx = sys.argv.index('--format')
        if fmt_idx + 1 < len(sys.argv):
            format_type = sys.argv[fmt_idx + 1].lower()
            if format_type not in ['yuv422', 'rgb565']:
                print(f"ERROR: Invalid format '{format_type}'. Use 'yuv422' or 'rgb565'")
                sys.exit(1)
            # Remove --format and its value from sys.argv
            sys.argv.pop(fmt_idx)
            sys.argv.pop(fmt_idx)  # Now fmt_idx points to the value
    
    # Check if reading from serial port
    if sys.argv[1] == '--serial' or sys.argv[1] == '-s':
        if len(sys.argv) < 3:
            print("ERROR: Please specify serial port name")
            print("Example: python convert_image.py --serial COM3 [output.bmp] [--format rgb565]")
            sys.exit(1)
        
        port_name = sys.argv[2]
        # Find output file - skip any .txt files (common mistake) and --format args
        output_file = 'output.bmp'  # Default
        for arg in sys.argv[3:]:
            if arg.startswith('--'):
                continue  # Skip --format and other flags
            if arg.endswith('.txt'):
                continue  # Skip .txt files (user probably meant output file)
            if '.' in arg:  # Has extension, likely output file
                output_file = arg.strip('[]')
                break
        
        print("Reading from serial port...")
        data_words = read_from_serial(port_name)
    else:
        # Reading from file
        input_file = sys.argv[1]
        if not os.path.exists(input_file):
            print(f"ERROR: File '{input_file}' not found!")
            print("\nOptions:")
            print("  1. Read from serial port: python convert_image.py --serial COM3 [output.bmp] [--format rgb565]")
            print("  2. Save serial output to a file first, then use: python convert_image.py <filename> [output.bmp] [--format rgb565]")
            print("\nAvailable serial ports:")
            try:
                ports = serial.tools.list_ports.comports()
                if ports:
                    for p in ports:
                        print(f"  {p.device} - {p.description}")
                else:
                    print("  (none found)")
            except:
                pass
            sys.exit(1)
        
        if len(sys.argv) > 2 and not sys.argv[2].startswith('--'):
            output_file = sys.argv[2].strip('[]')  # Remove brackets if user included them
        else:
            output_file = 'output.bmp'
        
        print(f"Reading serial dump from {input_file}...")
        data_words = parse_serial_dump_file(input_file)
    
    # Process single frame (from file or single frame from serial)
    process_frame(data_words, output_file, format_type)

def process_frame(data_words, output_file, format_type='yuv422'):
    """Process a single frame and save it to output_file."""
    if not data_words:
        print("ERROR: No data found!")
        return False
    
    print(f"Found {len(data_words)} words")
    expected_words = WIDTH * HEIGHT // 2
    print(f"Expected: {expected_words} words for {WIDTH}x{HEIGHT} YUV422")
    
    if len(data_words) < expected_words:
        print(f"WARNING: Only got {len(data_words)} words, expected {expected_words}")
        print("Image may be incomplete.")
    
    # Handle RGB565 format
    if format_type == 'rgb565':
        print(f"\nConverting RGB565 format...")
        # Ensure output file has a valid image extension
        if output_file.endswith('.txt'):
            # Replace .txt with .bmp
            output_file = output_file[:-4] + '.bmp'
        elif not output_file.endswith(('.bmp', '.png', '.jpg', '.jpeg')):
            # No valid image extension, add .bmp
            output_file = output_file + '.bmp'
        
        base_name = output_file.rsplit('.', 1)[0] if '.' in output_file else output_file
        ext = output_file.rsplit('.', 1)[1] if '.' in output_file else 'bmp'
        
        # Try both byte orders
        for byte_order in ['little', 'big']:
            img = convert_rgb565_to_image(data_words, byte_order=byte_order)
            if byte_order == 'little':
                filename = output_file
            else:
                filename = f"{base_name}_rgb565_{byte_order}.{ext}"
            img.save(filename)
            print(f"Saved: {filename} (RGB565, byte_order: {byte_order})")
        
        print("\nDone! Check the RGB565 images.")
        return
    
    # YUV422 format processing
    print(f"\nConverting YUV422 format...")
    
    # Analyze raw bytes first
    analyze_raw_bytes(data_words, num_samples=20)
    
    # Analyze and suggest best format
    suggested_config = analyze_and_suggest_format(data_words)
    
    # Additional diagnostic: Check Y/U/V values for color bars
    print("\n=== Color Bar YUV Analysis ===")
    print("Checking first 20 words to see Y/U/V distribution...")
    u_values_uyvy = []
    v_values_uyvy = []
    u_values_yuyv = []
    v_values_yuyv = []
    
    for i in range(min(20, len(data_words))):
        word = data_words[i]
        byte0 = (word >> 0) & 0xFF
        byte1 = (word >> 8) & 0xFF
        byte2 = (word >> 16) & 0xFF
        byte3 = (word >> 24) & 0xFF
        
        # Try UYVY interpretation
        u, y0, v, y1 = byte0, byte1, byte2, byte3
        u_values_uyvy.append(u)
        v_values_uyvy.append(v)
        
        # Try YUYV interpretation
        y0_alt, u_alt, y1_alt, v_alt = byte0, byte1, byte2, byte3
        u_values_yuyv.append(u_alt)
        v_values_yuyv.append(v_alt)
        
        if i < 5:  # Print first 5 in detail
            print(f"Word[{i}]: bytes=[{byte0:02x} {byte1:02x} {byte2:02x} {byte3:02x}] "
                  f"UYVY: U={u:3d} Y0={y0:3d} V={v:3d} Y1={y1:3d} | "
                  f"YUYV: Y0={y0_alt:3d} U={u_alt:3d} Y1={y1_alt:3d} V={v_alt:3d}")
    
    print(f"\nUYVY interpretation: U range={min(u_values_uyvy)}-{max(u_values_uyvy)} (span={max(u_values_uyvy)-min(u_values_uyvy)}), "
          f"V range={min(v_values_uyvy)}-{max(v_values_uyvy)} (span={max(v_values_uyvy)-min(v_values_uyvy)})")
    print(f"YUYV interpretation: U range={min(u_values_yuyv)}-{max(u_values_yuyv)} (span={max(u_values_yuyv)-min(u_values_yuyv)}), "
          f"V range={min(v_values_yuyv)}-{max(v_values_yuyv)} (span={max(v_values_yuyv)-min(v_values_yuyv)})")
    print("(For color bars, U and V should vary significantly - span should be >50)")
    
    # Check if U is constant (would explain missing blue)
    if max(u_values_uyvy) - min(u_values_uyvy) < 10:
        print("WARNING: U channel appears constant in UYVY interpretation - this would cause missing blue!")
    if max(u_values_yuyv) - min(u_values_yuyv) < 10:
        print("WARNING: U channel appears constant in YUYV interpretation - this would cause missing blue!")
    
    # Try all byte positions as potential U channel
    print("\n=== Testing all byte positions as U channel ===")
    for pos, label in [(0, 'byte0'), (1, 'byte1'), (2, 'byte2'), (3, 'byte3')]:
        u_test = [(data_words[i] >> (pos*8)) & 0xFF for i in range(min(20, len(data_words)))]
        u_span = max(u_test) - min(u_test)
        print(f"{label} as U: range={min(u_test)}-{max(u_test)}, span={u_span}")
    print()
    
    print("Converting YUV422 to RGB...")
    print("Trying multiple format combinations...")
    
    # Try different formats and U/V swap combinations
    base_name = output_file.rsplit('.', 1)[0] if '.' in output_file else output_file
    ext = output_file.rsplit('.', 1)[1] if '.' in output_file else 'bmp'
    
    # Systematic testing: Try ALL possible byte order interpretations
    # For color bars, we should see distinct vertical stripes
    # OV7670 config: TSLB=0x04 (YLAST), COM13=0x48 (no UVSWAP) -> UYVY format
    # But DCMI byte packing might change the order
    
    # All possible YUV422 format interpretations (4 bytes = 2 pixels)
    # Format: (byte0, byte1, byte2, byte3) interpretation
    format_interpretations = {
        'UYVY': ('u', 'y0', 'v', 'y1'),  # Standard UYVY
        'YUYV': ('y0', 'u', 'y1', 'v'),  # Standard YUYV
        'VYUY': ('v', 'y0', 'u', 'y1'),  # VYUY
        'YVYU': ('y0', 'v', 'y1', 'u'),  # YVYU
        'UVYY': ('u', 'v', 'y0', 'y1'),  # UVYY (uncommon)
        'VUYY': ('v', 'u', 'y0', 'y1'),  # VUYY (uncommon)
        'YYUV': ('y0', 'y1', 'u', 'v'),  # YYUV (uncommon)
        'YYVU': ('y0', 'y1', 'v', 'u'),  # YYVU (uncommon)
    }
    
    combinations = []
    
    # Test each format with different byte order reversals
    for fmt_name, fmt_bytes in format_interpretations.items():
        # Normal byte order (b0, b1, b2, b3)
        combinations.append((fmt_name.lower(), False, False, 'full', 0, fmt_name))
        combinations.append((fmt_name.lower(), True, False, 'full', 0, f'{fmt_name}_swapped'))
        # Reversed byte order (b3, b2, b1, b0)
        combinations.append((fmt_name.lower(), False, True, 'full', 0, f'{fmt_name}_rev'))
        combinations.append((fmt_name.lower(), True, True, 'full', 0, f'{fmt_name}_rev_swapped'))
    
    # Also try limited range
    combinations.append(('uyvy', False, False, 'limited', 0, 'UYVY_limited'))
    combinations.append(('yuyv', False, False, 'limited', 0, 'YUYV_limited'))
    
    # Also try treating as grayscale (just Y channel) to see if we can see structure
    print("\nTrying grayscale interpretation (Y channel only)...")
    img_gray = Image.new('RGB', (WIDTH, HEIGHT))
    pixels_gray = img_gray.load()
    pixel_idx = 0
    for word in data_words:
        byte0 = (word >> 0) & 0xFF
        byte1 = (word >> 8) & 0xFF
        byte2 = (word >> 16) & 0xFF
        byte3 = (word >> 24) & 0xFF
        # Try each byte position as Y
        for byte_val in [byte0, byte1, byte2, byte3]:
            if pixel_idx < WIDTH * HEIGHT:
                x = pixel_idx % WIDTH
                y = pixel_idx // WIDTH
                if y < HEIGHT:
                    pixels_gray[x, y] = (byte_val, byte_val, byte_val)
                pixel_idx += 1
            if pixel_idx >= WIDTH * HEIGHT:
                break
        if pixel_idx >= WIDTH * HEIGHT:
            break
    
    gray_file = f"{base_name}_grayscale.{ext}"
    img_gray.save(gray_file)
    print(f"Saved: {gray_file} (grayscale - all bytes as luminance)")
    
    for fmt, swap, rev, yuv_rng, offset, label in combinations:
        img = convert_to_image(data_words, format=fmt, swap_uv=swap, reverse_bytes=rev, yuv_range=yuv_rng, line_offset=offset)
        if fmt == 'uyvy' and not swap and yuv_rng == 'full' and offset == 0:
            filename = output_file  # Use original filename for first attempt
        else:
            filename = f"{base_name}_{label}.{ext}"
        
        img.save(filename)
        print(f"Saved: {filename} (format: {label}, range: {yuv_rng}, offset: {offset})")
    
    # CircuitDigest reference implementation
    # Based on TSLB=0x04, COM13=0x48 -> UYVY format
    print("\nTrying CircuitDigest reference approach (UYVY based on TSLB=0x04, COM13=0x48)...")
    img_cd1 = convert_to_image_circuitdigest(data_words)
    img_cd1.save(f"{base_name}_circuitdigest_UYVY.{ext}")
    print(f"Saved: {base_name}_circuitdigest_UYVY.{ext} (UYVY: b0=U, b1=Y0, b2=V, b3=Y1)")
    
    img_cd2 = convert_to_image_circuitdigest_reversed(data_words)
    img_cd2.save(f"{base_name}_circuitdigest_UYVY_rev.{ext}")
    print(f"Saved: {base_name}_circuitdigest_UYVY_rev.{ext} (UYVY reversed: b3=U, b2=Y0, b1=V, b0=Y1)")
    
    # Also try byte stream with UYVY (which should match CircuitDigest)
    print("\nTrying byte stream with UYVY format...")
    for swap in [False, True]:
        img_byte = convert_to_image_byte_stream(data_words, format='uyvy', swap_uv=swap, yuv_range='full')
        label = "UYVY_bytestream"
        if swap:
            label += "_swapped"
        filename = f"{base_name}_{label}.{ext}"
        img_byte.save(filename)
        print(f"Saved: {filename} (byte stream, UYVY, swap: {swap})")
    
    # Create a comprehensive diagnostic image that shows all interpretations side-by-side
    print("\nCreating diagnostic comparison image...")
    create_diagnostic_image(data_words, base_name, ext)
    
    # Test line alignment issues - sometimes the first word of each line is wrong
    print("\nTesting line alignment fixes...")
    for fmt in ['uyvy', 'yuyv', 'uvyy']:
        for offset in [-1, 1]:  # Try skipping first word or adding a word
            img = convert_to_image(data_words, format=fmt, swap_uv=False, reverse_bytes=False, 
                                 yuv_range='full', line_offset=offset)
            filename = f"{base_name}_{fmt}_offset{offset:+d}.{ext}"
            img.save(filename)
            print(f"Saved: {filename} (format: {fmt}, line offset: {offset})")
    
    print("\nDone!")
    print(f"Generated {len(combinations) + 2 + 6} images. Check which one looks correct!")
    print(f"Dimensions: {WIDTH}x{HEIGHT}")
    print("\nFor color bars, look for vertical stripes with distinct colors.")
    print("The correct interpretation should show clear color separation.")
    print("\nIf you see horizontal stripes, try the offset versions.")

if __name__ == '__main__':
    main()

