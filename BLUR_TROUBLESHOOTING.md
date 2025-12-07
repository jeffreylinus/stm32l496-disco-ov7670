# Troubleshooting Blurry Images

## Quick Checklist

1. ✅ **Physical Lens Focus** (MOST COMMON ISSUE)
2. ⚙️ **AEC/AGC Settings**
3. ⚙️ **Manual Exposure/Gain**
4. ⚙️ **Motion Blur**
5. ⚙️ **Lighting Conditions**

---

## 1. Physical Lens Focus (MOST LIKELY CAUSE)

The OV7670 has a **manual focus adjustment**. The test pattern works because it's digital, but real images need proper focus.

### How to Adjust Focus:

1. **Locate the focus ring** on the camera module (small threaded ring around the lens)
2. **Use a small screwdriver or tweezers** to rotate the lens:
   - **Clockwise** = focus on distant objects
   - **Counterclockwise** = focus on close objects
3. **Test and adjust** until images are sharp
4. **Typical focus distance**: 1 meter (3 feet) for fixed-focus modules

### If No Focus Ring:
- Some modules have a **set screw** on the side
- Loosen the screw, rotate the lens, then tighten

---

## 2. AEC/AGC Auto-Adjustment Issues

Auto Exposure Control (AEC) and Auto Gain Control (AGC) can cause blur if:
- They're still adjusting when you capture
- They're set to values that cause motion blur (slow shutter)

### Solution: Use Manual Settings

Uncomment the manual exposure/gain code in `ov7670_setup.c` (around line 520):

```c
// Disable AEC and AGC
uint8_t com8_val = 0;
HAL_I2C_Mem_Read(OV7670_I2C, (OV7670_I2C_ADDR_7B << 1), REG_COM8, 
                  I2C_MEMADD_SIZE_8BIT, &com8_val, 1, HAL_MAX_DELAY);
com8_val &= ~(COM8_AEC | COM8_AGC);  // Clear AEC and AGC bits
ov7670_write_reg(REG_COM8, com8_val);

// Set manual gain (0-255, higher = brighter but more noise)
ov7670_write_reg(REG_GAIN, 0x40);  // Start with 0x40, adjust as needed

// Set manual exposure (0-255, lower = brighter but may cause motion blur)
ov7670_write_reg(REG_AECH, 0x20);  // Start with 0x20, adjust as needed
```

### Or Use the Helper Function:

```c
// In your code, after camera init:
ov7670_set_manual_exposure_gain(0x20, 0x40);  // exposure, gain
```

**Adjust values:**
- **Exposure too low** (0x10): Image too dark
- **Exposure too high** (0x80): Motion blur (slow shutter)
- **Gain too low** (0x20): Image too dark
- **Gain too high** (0x80): Image noisy

---

## 3. Motion Blur

If objects are moving or camera is shaking:
- **Increase exposure** (faster shutter) = lower REG_AECH value
- **Increase gain** to compensate for less light
- **Ensure stable camera mount**

---

## 4. Lighting Conditions

- **Too dark**: AEC will use slow shutter = motion blur
  - Solution: Add more light or increase gain
- **Too bright**: Overexposed = loss of detail
  - Solution: Decrease exposure or gain

---

## 5. Diagnostic: Read Current AEC/AGC Values

Add this to your code to see what AEC/AGC are doing:

```c
uint8_t aec_val, gain_val;
if (ov7670_read_aec_agc(&aec_val, &gain_val) == HAL_OK) {
    char msg[64];
    snprintf(msg, sizeof(msg), "AEC=0x%02x Gain=0x%02x\r\n", aec_val, gain_val);
    uart_print(msg);
}
```

**Interpretation:**
- **AEC > 0x60**: Very slow shutter = likely motion blur
- **AEC < 0x10**: Very fast shutter = may be too dark
- **Gain > 0x80**: High gain = may be noisy

---

## 6. Test Pattern vs Real Image

- **Test pattern works**: Data capture is correct ✅
- **Real images blurry**: Camera settings or focus issue ⚠️

This confirms the problem is in camera configuration, not data capture.

---

## Recommended Testing Order

1. **First**: Adjust physical lens focus (most common fix)
2. **Second**: Try manual exposure/gain settings
3. **Third**: Check lighting conditions
4. **Fourth**: Read AEC/AGC values to diagnose

---

## Quick Test: Disable AEC/AGC

To quickly test if AEC is the problem, uncomment the manual settings code in `ov7670_setup.c` and rebuild. If images improve, AEC was the issue.

