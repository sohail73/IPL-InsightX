"""
Train the live win model:   python scripts/train_live_model.py
Output: models/live_win_pipeline.pkl  +  models/live_win_metrics.json
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.live_model import train_and_save

if __name__ == "__main__":
    train_and_save()
