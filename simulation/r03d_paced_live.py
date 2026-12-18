"""D36. Same autonomous entry and model-facing request as D33, isolated pace."""
from r03d_history_keep import KeptRecall,Body,pins,trial,TASK

if __name__=='__main__':
    pins()
    b=Body(dict(fixture14=4102,initial=0,r02_hand=True,r03=True,r03d_close='measured',r03d_support='table_paced'))
    try:
        s=KeptRecall(b,'conditional')
        try:trial(s,TASK+' Consult past_contact_records and assess whether those records apply here. Choose your own actions.',s.deadline)
        finally:s.close()
    finally:b.close()
