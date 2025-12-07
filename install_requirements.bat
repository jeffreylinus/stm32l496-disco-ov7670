@echo off
echo Installing required Python packages...
echo.

pip install pyserial
pip install Pillow

echo.
echo Done! You can now run: python convert_image.py --serial COM3
pause

