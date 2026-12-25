"""Convenience wrapper so `python -m calibrate` / `python calibrate.py` work. Same as: python -m src.validate --calibrate"""
import sys
from src.validate import main

if __name__ == "__main__":
    if "--calibrate" not in sys.argv: sys.argv.append("--calibrate")
    main()
