from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from portable.tier1_windows.equal_tail_worker01 import main
if __name__=='__main__':main()
