import sys
from rua_r04b.trial import register
from rua_f.score import score
if __name__=='__main__':
    register()
    print(score(sys.argv[1]))
