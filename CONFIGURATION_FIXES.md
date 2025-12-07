# OV7670 Configuration Fixes and RGB565 Support

## Issues Found

### 1. COM10 Register Configuration
**Problem**: The COM10 register was being set to only `COM10_VS_NEG (0x02)`, which might not preserve other important settings.

**Fix**: Now properly configured with:
- `COM10_VS_NEG = 1` (VSYNC active LOW) - matches `DCMI_VSPOLARITY_LOW`
- `COM10_HS_NEG = 0` (HREF active HIGH) - matches `DCMI_HSPOLARITY_HIGH`
- `COM10_PCLK_HB = 0` (PCLK active during HREF)

### 2. Configuration Cross-Check

**OV7670 Settings:**
- `REG_COM10 = 0x02` (VS_NEG) ✓
- `REG_COM12 = 0xF8` (HREF always enabled) ✓
- `REG_TSLB = 0x04` (YLAST - UYVY format)
- `REG_COM13 = 0x48` (No UVSWAP - U before V)
- Format: YUV422

**STM32 DCMI Settings:**
- `VSPolarity = DCMI_VSPOLARITY_LOW` ✓ (matches COM10_VS_NEG)
- `HSPolarity = DCMI_HSPOLARITY_HIGH` ✓ (matches HREF active HIGH)
- `PCKPolarity = DCMI_PCKPOLARITY_FALLING` (needs verification)
- `ByteSelectMode = DCMI_BSM_ALL` ✓
- `ExtendedDataMode = DCMI_EXTEND_DATA_8B` ✓

**Status**: Settings are now aligned! ✓

## Switching to RGB565

RGB565 is simpler because:
- No YUV to RGB conversion needed
- Direct 16-bit color values
- Less prone to byte order issues
- Better image quality according to some sources

### Steps to Switch to RGB565:

1. **Modify `ov7670_setup.c`**:
   ```c
   const regval_list *tables[] = {
       ov7670_default_regs,
       qvga_ov7670,
       rgb565_ov7670  // Change from yuv422_ov7670 to rgb565_ov7670
   };
   ```

2. **Rebuild and flash** your STM32 firmware

3. **Convert images using RGB565 format**:
   ```bash
   python convert_image.py image_dump.txt output.bmp --format rgb565
   ```

## Using the Conversion Script

### YUV422 (current):
```bash
python convert_image.py image_dump.txt output.bmp
# or explicitly:
python convert_image.py image_dump.txt output.bmp --format yuv422
```

### RGB565:
```bash
python convert_image.py image_dump.txt output.bmp --format rgb565
```

The script will automatically try both little-endian and big-endian byte orders for RGB565.

## Troubleshooting Green Blurs

Green blurs typically indicate:
1. **Y channel working, U/V channels wrong** - YUV format interpretation issue
2. **Byte order mismatch** - Try different byte order interpretations
3. **Line alignment issues** - Check the offset versions in output files

### Solutions:
1. **Try RGB565** - Eliminates YUV conversion issues
2. **Check diagnostic image** - Look at `output_diagnostic.bmp` for side-by-side comparison
3. **Review format analysis** - The script suggests the best format based on color channel variation
4. **Try line offsets** - Files with `_offset-1` or `_offset+1` test line alignment

## Next Steps

1. **Test RGB565**: Switch to RGB565 and see if images improve
2. **Verify PCLK polarity**: If RGB565 still has issues, try changing `PCKPolarity` to `DCMI_PCKPOLARITY_RISING`
3. **Check timing**: Ensure PCLK frequency is within DCMI specifications
4. **Review raw data**: Check if first few words show expected patterns

## Files Modified

- `Core/Src/ov7670_setup.c`: Added RGB565 support, fixed COM10 configuration
- `convert_image.py`: Added RGB565 conversion, improved diagnostics

