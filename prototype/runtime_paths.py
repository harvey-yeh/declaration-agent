"""Separate read-only bundled resources from per-user writable game data."""
import os
from pathlib import Path
import sys

APP_VERSION='v1.15.3'
WINDOW_SECONDS=5
RESOURCE_ROOT=Path(getattr(sys,'_MEIPASS',Path(__file__).resolve().parent))

def data_root():
    override=os.environ.get('DUEL_DATA_DIR')
    if override:return Path(override).expanduser().resolve()
    if getattr(sys,'frozen',False):
        return Path(os.environ.get('LOCALAPPDATA',Path.home()/'AppData'/'Local'))/'PokerDuel'
    return Path(__file__).resolve().parent/'data'

def replay_root():
    override=os.environ.get('DUEL_REPLAY_DIR')
    if override:return Path(override).expanduser().resolve()
    if getattr(sys,'frozen',False):
        folder=Path(sys.executable).resolve().parent
        if folder.name=='releases':folder=folder.parent
        elif folder.parent.name=='releases':folder=folder.parent.parent
        return folder/'牌譜'
    return Path(__file__).resolve().parent.parent/'牌譜'
