class Audit:
    allow_auto_action = False

    def check(self, p, facts, chunks, media):
        result = []
        for key, value in p["facts"].items():
            refs = [{"id": "submission:" + key, "body": value}]
            expected = (facts or {}).get(key)
            if expected is None:
                status = "unverified"
            else:
                refs.append({"id": p["reference"] + ":" + key, "body": expected})
                status = "verified" if expected == value else "contradicted"
            if status == "verified" and (media or not chunks):
                status = "partially_matched"
            result.append(
                dict(
                    claim=key + "=" + value,
                    verification_status=status,
                    citations=refs + chunks,
                )
            )
        result.sort(
            key=lambda x: [
                "contradicted",
                "unverified",
                "partially_matched",
                "verified",
            ].index(x["verification_status"])
        )
        return ["mandatory human audit"], result
