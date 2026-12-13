from score14m import *
import hashlib


def check():
    src = {k: original(p, "request")["messages"][0]["content"] for k, p, _ in jobs()}
    assert len(src) == 96
    for (i, c, t, m), parts in src.items():
        if m == "near":
            assert parts[1] == src[i, "", t, "id"][0]
            assert [parts[0], parts[2]] == src[i, c, "", "motion"][:-1]
    allrows = load()
    assert set(allrows) == {"orig", "long", "high", "astra_low", "astra_high"}
    for name, data in allrows.items():
        assert len(data) == 128
        assert set(data) == set(allrows["orig"])
        expected = "gpt-6.3-astra" if name.startswith("astra") else "qwen4"
        assert all(expected in x["model"] for x in data.values())
    for suffix in ["", "_last"]:
        metrics = read(OUT / f"scores{suffix}.json")
        for name, t in metrics.items():
            for m in ["far", "near", "repeat", "agree", "split"]:
                row = t[m]
                assert sum(row["counts"].values()) == 32
                assert row["logical"]["requests"] == (
                    64 if m in ["agree", "split"] else 32
                )
    print(
        "paired RGB, counts, returned model aliases, strict and sensitivity denominators OK"
    )


if __name__ == "__main__":
    check()
