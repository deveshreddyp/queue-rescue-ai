"""Local intent classifier for the QueueRescue desk. No network or external weights.

Use this only to choose an operation. Check the previous offer in application
state, execute a read-only planner and render the verified fields separately.
"""
import re
import unicodedata
from pathlib import Path

import numpy as np

LABELS = ('find_cover', 'next_cover', 'check_queue', 'clarify')


def examples():
    label = None
    for line in Path(__file__).with_name('utterances.txt').read_text(encoding='utf8').splitlines():
        if line.startswith('['):
            label = line.strip('[]')
            if label not in LABELS:
                raise ValueError(label)
        elif line.strip():
            if not label:
                raise ValueError('Training label missing')
            yield line.strip(), label


TRAIN = list(examples())
# A policy veto sits outside the learned classifier. It only returns clarify.
# This is a conservative filter, never an authorization check. The service has
# no booking, messaging or mutation tools, including if this filter misses.
VETO = re.compile(
    r"\b(?:book|reserve|hold|lock|confirm|cancel|drop|reschedule|rebook|"
    r"assign|reassign|delete|remove|erase|edit|modify|postpone|move|swap|"
    r"notify|text|message|email|send|fax|sms|contact|print|export|"
    r"approve|accept|commit|write|schedule it|save|apply|finalize|finalise|update|"
    r"earlier|yesterday|tomorrow|tonight|"
    r"names?|address|phone|diagnosis|"
    r"prescription|billing|invoice|payment|price|cost|insurance|"
    r"dob|symptoms?|medical records?)\b|"
    r"\b(?:call|ring) (?:the|those|them|a|our|every|all|everyone|patient|visit|people)\b|"
    r"\b(?:how late|do not|don t|bring .{0,30}forward|make (?:it|that) official)\b"
)
STOP = set("""
a an and are as at be can could do does for give got have i if in is me my
of on our please s show tell the there this to today us we what would you check
""".split())


def normalize(text):
    return ' '.join(re.findall(r'[a-z0-9]+', unicodedata.normalize('NFKC', text).casefold()))


def features(text):
    # Each content word supplies one unigram plus unit-scaled 3- and 4-grams.
    # Adjacent word pairs preserve some local order. Clip repeated features.
    words = [w for w in normalize(text).split() if w not in STOP]
    f = {}
    for word in words:
        f['w:' + word] = 1.
        pad = '^' + word + '$'
        for n in (3, 4):
            for i in range(len(pad) - n + 1):
                f['c:' + pad[i:i+n]] = .65 / np.sqrt(len(word))
    for left, right in zip(words, words[1:]):
        f['p:' + left + ' ' + right] = .65
    return f


class Router:
    """Linear ridge regression on unit vectors, fitted in the dual.

    Scores need not sum to one. The thresholds are engineering choices for a
    simulation, not estimates of calibrated probability.
    """
    def __init__(self):
        rows = [features(text) for text, _ in TRAIN]
        keys = sorted({k for row in rows for k in row})
        self.index = {k: i for i, k in enumerate(keys)}
        x = np.stack([self.vector(row) for row in rows])
        y = np.eye(len(LABELS))[[LABELS.index(label) for _, label in TRAIN]]
        dual = np.linalg.solve(x @ x.T + .4 * np.eye(len(rows)), y)
        self.weights = x.T @ dual

    def vector(self, row):
        x = np.zeros(len(self.index))
        for k, v in row.items():
            if k in self.index:
                x[self.index[k]] = v
        return x / (np.linalg.norm(x) or 1.)

    def explain(self, text):
        if not isinstance(text, str) or len(text) > 512:
            return dict(label='clarify', reason='input_limit', scores={})
        row = features(text)
        x = self.vector(row)
        raw = np.einsum('i,ij->j', x, self.weights)
        scores = {label: round(float(v), 6) for label, v in zip(LABELS, raw)}
        top, second = np.argsort(-raw, kind='stable')[:2]
        label, reason = LABELS[top], 'classifier'
        if VETO.search(normalize(text)):
            label, reason = 'clarify', 'policy'
        elif raw[top] < .22 or raw[top] - raw[second] < .10:
            label, reason = 'clarify', 'low_margin'
        return dict(label=label, reason=reason, scores=scores)

    def predict(self, text):
        return self.explain(text)['label']
