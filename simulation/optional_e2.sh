set -eu
src=$PWD
cd ../../e2/simulation
source ../../v18i/env
cp "$src"/*.py .
sed -i "s/==.v19e./=='e2'/;s/if np.linalg.norm(end-start)/if self.ops < 2 or np.linalg.norm(end-start)/" via19e.py
python3 -B via19e.py
sed -i 's/count >= 230/count >= 400/;s/count + 6 > 230/count + 6 > 400/' panda11.py
sed -i 's/len(t)<=230/len(t)<=400/' audit19d.py
for k in P8 P7; do
 test ! -e runs/FQ18f/$k || exit 1
 ../../env/bin/python -B optional_e2.py "$k" >"../FQ$k.log" 2>&1
 bash ../../v18j/bench audit19d.py "FQ/$k" >"../FQ$k.audit" 2>>"../FQ$k.log"
done
