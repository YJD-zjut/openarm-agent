from return18n import Return
from resume18n import resume
import sys
if __name__=='__main__':
 for x in sys.argv[1:]:
  resume(x[2:],int(x[1]),'N'+x[0],Return if x[0] in ('Z','Y') else None)
