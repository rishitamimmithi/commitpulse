"""The fun layer: author archetypes (band instruments) and the repo's musical key.

These are descriptive labels built from real statistics — not predictions.
"""

from __future__ import annotations

import hashlib
from collections import Counter, defaultdict

from .features import CommitFeatures

ROOTS = ["C", "Cs", "D", "Ds", "E", "F", "Fs", "G", "Gs", "A", "As", "B"]


def author_profiles(feats: list[CommitFeatures], types: list[str]) -> list[dict]:
    stats: dict[str, dict] = defaultdict(lambda: {"commits": 0, "churn": 0, "off": 0, "refactor": 0, "fix": 0, "feat": 0})
    names: dict[str, str] = {}
    human = [(f, t) for f, t in zip(feats, types, strict=True) if not f.is_bot and not f.is_merge]
    for f, t in human:
        s = stats[f.author_id]
        names[f.author_id] = f.author_name
        s["commits"] += 1
        s["churn"] += f.churn
        s["off"] += f.offhours
        s["refactor"] += t == "refactor"
        s["fix"] += t == "fix"
        s["feat"] += t == "feat"

    total = max(1, len(human))
    profiles = []
    for aid, s in sorted(stats.items(), key=lambda kv: -kv[1]["commits"]):
        n = s["commits"]
        share, avg_churn = n / total, s["churn"] / n
        off, refac, fix, feat = s["off"] / n, s["refactor"] / n, s["fix"] / n, s["feat"] / n
        if off >= 0.3:
            archetype, instrument = "Night Owl", "electric_guitar"
        elif refac >= 0.3:
            archetype, instrument = "Clean Refactorer", "cello"
        elif fix >= 0.4:
            archetype, instrument = "Firefighter", "snare"
        elif avg_churn > 300:
            archetype, instrument = "Big-Batch Builder", "synth"
        elif feat >= 0.4:
            archetype, instrument = "Feature Shipper", "piano"
        else:
            archetype, instrument = "Steady Builder", "drums"
        profiles.append({
            "id": aid,
            "name": names[aid],
            "commits": n,
            "share": round(share, 3),
            "avg_churn": round(avg_churn, 1),
            "offhours_ratio": round(off, 3),
            "refactor_ratio": round(refac, 3),
            "fix_ratio": round(fix, 3),
            "archetype": archetype,
            "instrument": instrument,
            # [share, avg_churn, offhours, refactor] — used by the synth for timbre
            "dna_vector": [round(share, 3), round(avg_churn, 1), round(off, 3), round(refac, 3)],
        })
    return profiles


def repo_key(owner: str, repo: str, types: list[str], feats: list[CommitFeatures]) -> dict:
    digest = hashlib.sha1(f"{owner}/{repo}".lower().encode()).digest()
    root = ROOTS[digest[0] % 12]
    n = max(1, len(types))
    c = Counter(types)
    off = sum(f.offhours for f in feats) / max(1, len(feats))
    if c["fix"] / n > 0.35:
        mode, character = "phrygian", "firefighting"
    elif off > 0.25:
        mode, character = "harmonic_minor", "nocturnal"
    elif c["refactor"] / n > 0.2:
        mode, character = "dorian", "methodical"
    elif c["feat"] / n > 0.35:
        mode, character = "major", "expansive"
    else:
        mode, character = "pentatonic", "steady"
    return {"root": root, "mode": mode, "character": character}
