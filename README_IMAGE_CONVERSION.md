# Converting Serial Dump to Image

## Quick Start

1. **Save your serial output to a text file** (e.g., `image_dump.txt`)
   - Copy all lines from `[00000] = 0x...` to `[02015] = 0x...`
   - Or save the entire serial output

2. **Run the conversion script:**
   ```bash
   python convert_image.py image_dump.txt output.bmp
   ```

3. **View the image:**
   - Open `output.bmp` in any image viewer

## Requirements

Install Python and PIL (Pillow):
```bash
pip install Pillow
```

## Format Details

- **Camera Format:** YUV422 (YUYV)
- **Resolution:** 320x240 (QVGA)
- **Data Format:** Each 32-bit word contains 2 pixels:
  - Byte 0: Y0 (luminance of pixel 0)
  - Byte 1: U0 (chrominance U)
  - Byte 2: Y1 (luminance of pixel 1)
  - Byte 3: V0 (chrominance V)

## Alternative: Using ImageMagick

If you have ImageMagick installed, you can also convert raw YUV422 data:

```bash
# First, extract hex values to binary
python -c "
import sys
import re
data = []
for line in sys.stdin:
    m = re.search(r'0x([0-9a-fA-F]+)', line)
    if m:
        val = int(m.group(1), 16)
        data.append(struct.pack('<I', val))
sys.stdout.buffer.write(b''.join(data))
" < image_dump.txt > image.raw

# Convert to image
convert -size 320x240 -depth 8 yuv422:image.raw output.png
```

## Troubleshooting

- **Image looks wrong:** The byte order might be different. Try swapping U and V in the conversion.
- **Partial image:** Make sure you captured all 38,400 words (for full 320x240 frame).
- **Colors look off:** The YUV to RGB conversion uses ITU-R BT.601 standard. You may need to adjust for different color spaces.

