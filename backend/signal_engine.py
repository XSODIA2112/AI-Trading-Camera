"""Fail-safe signal policy. No signal without validated evidence."""
def make_signal(chart: dict, analysis: dict) -> dict:
    if not chart.get("detected") or not analysis.get("ready"):
        reasons = [chart.get("reason"), analysis.get("reason")]
        return {
            "decision": "WAIT",
            "entry": None,
            "duration": None,
            "confidence": None,
            "reason": " ".join(x for x in reasons if x)
        }
    # Deliberately disabled until the full pipeline has been independently tested.
    return {
        "decision": "WAIT",
        "entry": None,
        "duration": None,
        "confidence": None,
        "reason": "Signal generation is disabled in this prototype."
    }
