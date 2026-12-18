"""Developer-only EXP01-D2 control. Never import as an Agent tool."""
from r03d_support_trial import pins,Body,Landing,probe
if __name__=='__main__':
    pins()
    b=Body(dict(fixture14=4102,initial=0,r02_hand=True,r03=True,r03d_close='measured',r03d_support='table_anchor'))
    try:
        s=Landing(b,'conditional')
        try:probe(s,landing=True,dx=-.10)
        finally:s.close()
    finally:b.close()
