"""Paired identification on cyclic layouts. No evaluation inside this process."""
from unified10 import SimBody, Scene, HERE, np, put, Image
from agent import local
import time, json, base64, cv2

PROMPT = (
    "定位图中指定的物体，返回紧贴可见区域的[xmin,ymin,xmax,ymax]整数数组（各轴0..1000）。不存在则返回空数组。只返回JSON数组。目标："
)


def main():
    root = HERE / "runs" / "detect10"
    root.mkdir()
    for i in range(3):
        places = [(0.001, -0.12), (0.03, 0.04), (-0.08, 0.14)]
        objs = [
            [*places[(i + j) % 3], 0.2, c]
            for j, c in enumerate(["yellow", "red", "blue"])
        ]
        b = SimBody(
            dict(
                objects=objs,
                shapes09=[
                    ["arc", [0.14, 0.032, 0.04]],
                    ["fruit", [0.065, 0.06, 0.058]],
                    ["flask", [0.05, 0.05, 0.095]],
                ],
            )
        )
        try:
            d = root / str(i)
            d.mkdir()
            b.get_robot_snapshot()
            view = b.view("d415")
            put(d / "identity.json", dict(run=b.run.name, snapshot=b.snap))
            raw = (b.run / (b.snap + "d415.png")).read_bytes()
            for name in ["banana", "apple", "bottle", "scissors"]:
                data = dict(
                    model="qwen4",
                    temperature=0,
                    max_tokens=512,
                    reasoning_effort="low",
                    messages=[
                        dict(
                            role="user",
                            content=[
                                dict(type="text", text=PROMPT + name),
                                dict(
                                    type="image_url",
                                    image_url=dict(
                                        url="data:image/png;base64,"
                                        + base64.b64encode(raw).decode()
                                    ),
                                ),
                            ],
                        )
                    ],
                )
                put(d / (name + ".request.json"), data)
                r = {}
                start = time.perf_counter()
                try:
                    res = local(data)
                    r.update(response=res, model_s=time.perf_counter() - start)
                    text = res["choices"][0]["message"]["content"].strip()
                    if text.startswith("```json") and text.endswith("```"):
                        text = text[7:-3].strip()
                    box = json.loads(text)
                    if (
                        not isinstance(box, list)
                        or len(box) not in (0, 4)
                        or any(type(x) != int or not 0 <= x <= 1000 for x in box)
                    ):
                        raise ValueError("format")
                    r["box"] = box
                    if box:
                        row, _ = b.scene.measure(view, name, box, d)
                        r["measurement"] = row
                except Exception as e:
                    r["error"] = str(e)[:200]
                r["wall_s"] = time.perf_counter() - start
                put(d / (name + ".result.json"), r)
                print(i, name, r.get("box"), r.get("error"), flush=True)
        finally:
            b.close()


if __name__ == "__main__":
    main()
