from ..guard import unsafe, intent


class Commerce:
    allow_auto_action = True

    def check(self, p, o, chunks, media):
        reasons = []
        if "prediction" in p:
            reasons.append(
                "classifier abstained, manual follow-up required"
                if p["issue"] == "unknown"
                else "inferred remedy requires reviewer confirmation"
            )
        if unsafe(p["message"]) or intent(p["message"]) != p["issue"]:
            reasons.append("ambiguous or unsafe statement")
        if not o or not o["confirmed_issue"]:
            reasons.append("independent order evidence missing")
        elif o["confirmed_issue"] != p["issue"]:
            reasons.append("issue mismatch")
        if o:
            if o["method"] != p["method"]:
                reasons.append("payment mismatch")
            if p["action"] == "refund" and o["method"] != "UPI":
                reasons.append("COD cannot be refunded here")
            if o["amount"] > 2000:
                reasons.append("over cap")
            if o["risk_score"] >= 30 or o["repeat"]:
                reasons.append("risk or repeat claim")
            if not 0 <= o["age"] <= 7:
                reasons.append("outside window")
            if o["resolved"]:
                reasons.append("already resolved")
        if media:
            reasons.append("attachment requires independent review")
        citations = [{"id": "submission", "body": p["issue"]}]
        if "prediction" in p:
            citations = [
                dict(id="submission", body="unlabelled complaint"),
                dict(id=p["prediction"]["model"], body=p["issue"]),
            ]
        if o:
            citations.append(
                {
                    "id": "order:" + o["id"],
                    "body": str(o["confirmed_issue"]) + " / " + o["method"],
                }
            )
        policy = [x for x in chunks if x["id"] == "commerce-v1"]
        if not policy:
            reasons.append("no controlling policy")
        status = (
            "contradicted"
            if any("mismatch" in r for r in reasons)
            else "unverified"
            if reasons
            else "verified"
        )
        return reasons, [
            dict(
                claim=p["issue"],
                verification_status=status,
                citations=citations + policy,
            )
        ]
