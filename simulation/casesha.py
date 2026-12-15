from fixtures18f import cases
for key,num,item,index in [('U',3301,'butter',14),('K',3302,'ketchup',29)]:
    cases[key]=num,f'libero_object/pick_up_the_{item}_and_place_it_in_the_basket',index
if __name__=='__main__':
    from pathlib import Path
    exec("if True:\n"+Path("fixtures18f.py").read_text().split("if __name__=='__main__':\n")[1])
