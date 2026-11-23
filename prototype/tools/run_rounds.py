"""Autonomous major rounds (run with .rl-cuda-venv): start, stop, status."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from rl_duel.rounds import main

if __name__=='__main__':main()
