# Critical Fixes for Image Issues

## Issues Fixed:

### 1. **"Right Side on Left Side" - Line Width Issue** ⚠️ CRITICAL
**Problem**: Part of right side of image appears on left side

**Root Cause**: HREF register was set to `0xa4` which may be causing wrong line width (capturing 640 pixels instead of 320)

**Fix**: Changed `REG_HREF` from `0xa4` to `0xb6` in `qvga_ov7670[]` table
- This should fix the line wrapping issue
- `0xb6` matches the VGA default and should work correctly for QVGA

### 2. **Top Bars Still Present**
**Fix**: Increased `REG_VSTART` from `0x0A` to `0x0C` to skip more corrupted top lines

### 3. **Green Tint**
**Fixes Applied**:
- Increased Red gain to `0x80` (from `0x70`)
- Increased Blue gain to `0x60` (from `0x50`)
- Increased AWB stabilization delay to 1000ms

### 4. **Continuous Capture Loop**
**Added**: 
- Function `dcmi_dma_clear_frame_ready()` to properly clear frame flag
- Automatic frame capture loop (captures 3 frames, then stops)
- Frame counter to track captures

## Changes Made:

### `Core/Src/ov7670_setup.c`:
- `REG_HREF`: `0xa4` → `0xb6` (fixes line width)
- `REG_VSTART`: `0x0A` → `0x0C` (skips more top lines)
- `REG_RED`: `0x70` → `0x80` (reduces green tint)
- `REG_BLUE`: `0x50` → `0x60` (balances colors)
- AWB delay: `500ms` → `1000ms` (better color stabilization)

### `Core/Src/main.c`:
- Added continuous capture loop (3 frames)
- Proper frame ready flag clearing
- Frame counter

### `Core/Src/dcmi_dma.c` & `Core/Inc/dcmi_dma.h`:
- Added `dcmi_dma_clear_frame_ready()` function

## Testing:

1. **Rebuild and flash** firmware
2. **Test with test pattern** - should have no bars at top, correct line width
3. **Test with real image** - should have:
   - No "right side on left" wrapping
   - Reduced green tint
   - Fewer/no top bars
   - Better focus (if lens adjusted)

## If Issues Persist:

### "Right side on left" still present:
- Try different HREF values: `0xc8`, `0xd0`, or `0xe0`
- Check if we're capturing 640 pixels - may need to adjust HSTART/HSTOP
- Verify DCMI is configured for correct line width

### Green tint still present:
- Try disabling AWB and using manual color gains
- Adjust `REG_RED` and `REG_BLUE` further
- Check lighting (fluorescent lights can cause green tint)

### Top bars still present:
- Increase `VSTART` further: `0x0E`, `0x10`
- Check `REG_PSHFT` value (try `0x02` or `0x03`)
- Verify DCMI VSYNC timing

### Still blurry:
- **Physical lens focus** - MUST adjust manually (OV7670 has no autofocus)
- Check if capturing correct window (VSTART/VSTOP)
- Try manual exposure/gain (disable AEC)

