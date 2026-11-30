"""Knowledge graph of grammar topics (FR1).

The 12 topics are the CANDIDATE list from the proposal; the prerequisite edges
are ILLUSTRATIVE and must be validated with the Project Owner.
"""
TOPICS = {
    1: "Compound-word spelling and word spacing",
    2: "Hyphenation",
    3: "Capitalisation",
    4: "Long-vowel spelling",
    5: "Punctuation in complex sentences",
    6: "Direct speech and quotation punctuation",
    7: "Introductory expressions",
    8: "Case and possessive suffixes",
    9: "Numerals and noun combinations",
    10: "Verb tense and mood",
    11: "Constrained word order and redundancy",
    12: "Paronyms, phraseological units, word choice",
}
# topic -> list of prerequisite topics (empty list = starting topic)
PREREQ = {
    3: [], 4: [], 8: [],
    1: [4], 2: [1], 9: [8], 10: [8], 11: [10], 5: [11], 6: [5], 7: [5], 12: [9],
}
UNLOCK_THRESHOLD = 0.6


def topological_order(prereq=PREREQ):
    """Kahn's algorithm. Raises ValueError if the graph has a cycle."""
    indeg = {t: len(ps) for t, ps in prereq.items()}
    children = {t: [] for t in prereq}
    for t, ps in prereq.items():
        for p in ps:
            if p not in prereq:
                raise ValueError(f"unknown prerequisite {p} for topic {t}")
            children[p].append(t)
    ready = sorted(t for t, d in indeg.items() if d == 0)
    order = []
    while ready:
        t = ready.pop(0)
        order.append(t)
        for c in sorted(children[t]):
            indeg[c] -= 1
            if indeg[c] == 0:
                ready.append(c)
    if len(order) != len(prereq):
        raise ValueError("prerequisite graph contains a cycle")
    return order


def unlocked_topics(mastery, prereq=PREREQ, threshold=UNLOCK_THRESHOLD):
    """Topics whose prerequisites all have mastery >= threshold."""
    return [t for t, ps in prereq.items() if all(mastery[p] >= threshold for p in ps)]
