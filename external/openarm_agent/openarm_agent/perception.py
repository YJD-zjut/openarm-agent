from dataclasses import dataclass, field


@dataclass
class Scene:
    objects: dict = field(default_factory=lambda: {
        "red_block": "红色方块", "green_block": "绿色方块",
    })
    containers: dict = field(default_factory=lambda: {
        "blue_box": "蓝色盒子", "yellow_box": "黄色盒子",
    })
    contents: dict = field(default_factory=dict)
    observed: bool = False
    approached: str | None = None
    held: str | None = None
    lifted: bool = False
    above: str | None = None
