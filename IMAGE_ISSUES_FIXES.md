# Image Issues and Fixes Applied

## Issues Reported:
1. ❌ **No autofocus** - OV7670 is fixed-focus (no autofocus)
2. ❌ **Green tint** - White balance issue
3. ❌ **Top of image has noise/solid bar** - Window/crop settings
4. ❌ **Still blurry** - Focus or exposure issue
5. ❌ **Test image also had horizontal bars at top** - Window settings

---

## Fixes Applied:

### 1. Fixed Top Image Corruption (Horizontal Bars)
**Problem**: First few lines of image are corrupted/noisy

**Fix**: 
- Increased `VSTART` from `0x02` to `0x06` to skip corrupted top lines
- Added `REG_PSHFT` (pixel shift) for line alignment

**Location**: `qvga_ov7670[]` table in `ov7670_setup.c`

### 2. Fixed Green Tint (White Balance)
**Problem**: Images have green color cast

**Fixes**:
- Ensured AWB (Auto White Balance) is enabled
- Adjusted color gains:
  - Red gain: `0x70` (increased from `0x60`)
  - Blue gain: `0x50` (increased from `0x40`)
- Added 500ms delay for AWB to stabilize

**Location**: `ov7670_init()` function

### 3. Blurry Images
**Possible Causes**:
1. **Physical focus** - OV7670 has fixed-focus lens (no autofocus)
2. **Wrong window** - Capturing wrong part of sensor
3. **Exposure too slow** - Motion blur

**Solutions**:
- **Physical focus**: Manually adjust lens ring
- **Window settings**: Already fixed with VSTART adjustment
- **Exposure**: AEC should handle this, but may need manual settings

---

## About Autofocus:

**OV7670 does NOT have autofocus**. It's a fixed-focus camera with manual adjustment:

1. **Locate the focus ring** around the lens
2. **Rotate with small screwdriver**:
   - Clockwise = focus on distant objects
   - Counterclockwise = focus on close objects
3. **Typical focus distance**: ~1 meter (3 feet)

---

## Testing the Fixes:

1. **Rebuild and flash** your firmware
2. **Test with test pattern first** - should have no bars at top
3. **Test with real image** - should have:
   - No green tint (or much reduced)
   - No noise bars at top
   - Better focus (if lens is adjusted)

---

## If Issues Persist:

### Green Tint Still Present:
- Try disabling AWB and using manual color gains
- Adjust `REG_RED` and `REG_BLUE` values
- Check lighting conditions (fluorescent lights can cause green tint)

### Top Bars Still Present:
- Try increasing `VSTART` further (0x08, 0x0A)
- Check `REG_PSHFT` value (try 0x01 or 0x02)
- Verify DCMI is starting capture at correct time

### Still Blurry:
- **First**: Adjust physical lens focus
- **Second**: Check if capturing correct window (VSTART/VSTOP)
- **Third**: Try manual exposure/gain (disable AEC)

---

## Window Settings Explained:

- **VSTART (0x06)**: First valid line to capture (skips top)
- **VSTOP (0x7A)**: Last valid line to capture
- **HSTART (0x16)**: First valid pixel in line (skips left edge)
- **HSTOP (0x04)**: Last valid pixel in line

These define the "window" of the sensor to capture. If VSTART is too low, you capture invalid/corrupted lines at the top.

