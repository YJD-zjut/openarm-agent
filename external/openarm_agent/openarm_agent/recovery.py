from .config import MAX_FAILURES


def recovery_feedback(result, failures):
    if result["ok"]:
        return None
    return {
        "failure_type": result.get("error") or "verification_failed",
        "attempt": failures,
        "continue": failures < MAX_FAILURES,
        "guidance": "根据失败反馈和最新状态，从可用技能中选择下一步。",
    }
