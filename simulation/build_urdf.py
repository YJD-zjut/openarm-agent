from pathlib import Path
import xml.etree.ElementTree as ET
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from prepare_stock_gripper_gravity_urdf import set_stock_hand_inertials

root = ET.parse("v10.urdf")
for j in root.findall("joint"):
    if j.get("name").endswith("hand_tcp_joint"):
        j.find("origin").set("xyz", "0 -0.0 0.067")
set_stock_hand_inertials(root.getroot(), ("left", "right"))
root.write("stock.urdf", encoding="unicode", xml_declaration=True)
