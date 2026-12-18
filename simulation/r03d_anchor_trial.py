"""No generation. Preserve command identities and original guard/evaluator."""
import sys
from r03c import Body,Workspace,pins
from r03c_loaded import check
from r03d_fork import branch

if __name__=='__main__':
    if sys.argv[1:] not in (['1'],['2'],['original']):raise ValueError('trial')
    pins()
    arm=Body(dict(fixture14=4102,initial=0,r02_hand=True,r03=True,r03d_close='measured'))
    try:
        s=Workspace(arm,'conditional')
        try:(check if sys.argv[1]=='original' else branch)(s)
        finally:s.close()
    finally:arm.close()
