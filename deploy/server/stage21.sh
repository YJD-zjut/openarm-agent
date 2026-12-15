set -eu
D=$(cd "$(dirname "$0")" && pwd -P)
root=$(realpath "$D/../..")
out=$(realpath "$1")
mkdir -p "$out/a21/simulation/runs"
for f in docs integrations src config external assets;do ln -s "$root/$f" "$out/a21/$f";done
cp "$root"/simulation/*.py "$out/a21/simulation/"
cd "$out/a21/simulation"
cp -r "$D/fixtures21" runs/cross14
sed -i "s/==.v19e./=='a21'/;s/if np.linalg.norm(end-start)/if self.ops < 2 or np.linalg.norm(end-start)/" via19e.py
python3 -B via19e.py
sed -i 's/count >= 230/count >= 400/;s/count + 6 > 230/count + 6 > 400/' panda11.py
sed -i 's/len(t)<=230/len(t)<=400/' audit19d.py
sed -i 's/model="qwen4"/model="Qwen3.5-4B"/' study.py
