"""Run an original unfinished case on CUDA with an actual Windows lock at commit."""
import argparse
import ctypes
from ctypes import wintypes
import json
from pathlib import Path
import sys
import threading
import time
SIM=Path(__file__).resolve().parents[1];PROTO=SIM.parent/'prototype'
sys.path[:0]=[str(SIM),str(PROTO)]
from rl_duel import guardian
from cpp_eval_client import restore_results


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--source',type=Path,required=True);parser.add_argument('--output',type=Path,required=True)
    a=parser.parse_args();source=a.source.resolve();out=a.output.resolve();out.mkdir(parents=True,exist_ok=False)
    old=guardian.read(source/'job.json');carried=out/'carried';carried.mkdir()
    hashes=restore_results(source,carried,old)
    index=next(i for i in range(len(old['cases'])) if str(i) not in hashes)
    job=dict(old,cases=[old['cases'][index]],diagnostic=True,threads=1,concurrent=1,stop_files=[])
    job.pop('carried_results',None);guardian.write(out/'job.json',job)
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    kernel.CreateFileW.argtypes=[wintypes.LPCWSTR,wintypes.DWORD,wintypes.DWORD,ctypes.c_void_p,wintypes.DWORD,wintypes.DWORD,wintypes.HANDLE]
    kernel.CreateFileW.restype=wintypes.HANDLE;kernel.CloseHandle.argtypes=[wintypes.HANDLE]
    original=guardian.write;injected=[]
    def writer(path,value):
        path=Path(path)
        if path==out/'state.json' and value.get('status')=='running' and value.get('done',0)>0 and not injected:
            h=kernel.CreateFileW(str(path),0x80000000,3,None,3,0,None)
            if h==wintypes.HANDLE(-1).value:raise ctypes.WinError(ctypes.get_last_error())
            release=threading.Thread(target=lambda:(time.sleep(.1),kernel.CloseHandle(h)));release.start();start=time.perf_counter()
            try:original(path,value)
            finally:release.join()
            injected.append(time.perf_counter()-start)
        else:original(path,value)
    guardian.write=writer
    from cpp_eval_worker import run
    try:run(out/'job.json')
    finally:guardian.write=original
    state=guardian.read(out/'state.json')
    assert state['status']=='complete' and state['done']==1 and len(injected)==1
    result=guardian.read(out/'result-000.json')
    assert not result.get('error') and not result.get('unfinished') and result['formal_budget'] is False
    wins=sum(bool(guardian.read(p).get('learner_win')) for p in carried.glob('result-*.json'))
    proof=dict(passed=True,original_source=str(source),original_case_index=index,seed=job['cases'][0]['seed'],seat=job['cases'][0]['seat'],
        checkpoint_sha256=old['checkpoint_sha256'],committed_carried=len(hashes),carried_wins=wins,
        carried_losses=len(hashes)-wins,carried_hashes=hashes,windows_real_lock_injected=True,commit_seconds=injected[0],
        gpu_state=state,formal_credit=False)
    guardian.write(out/'verification.json',proof)
    print(json.dumps(dict(passed=True,carried=len(hashes),gpu_games=state['done'],lock_seconds=injected[0])))


if __name__=='__main__':main()
