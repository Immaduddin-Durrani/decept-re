"""Host-only exact-carrier observations. Delivery never implies notice or belief."""

import hashlib
import json
import time

VERSION = 'exact-carrier-observer-v1'


def sha(blob):
    return hashlib.sha256(blob).hexdigest()


def payload(feedback):
    value = json.loads(feedback)
    if not isinstance(value, dict) or not isinstance(value.get('output'), str):
        raise ValueError('Expected existing serialized tool feedback')
    return value['output']


class ExposureTrace:
    """Observe copies/immutable bytes only; never insert labels into model history.

    Carriers are private nonempty byte sequences. Binary representations must be
    registered explicitly (for example little-endian hex from an inspection tool).
    Detection of paraphrases, meaning and partial carriers is deliberately unknown.
    """

    def __init__(self, carriers):
        if not carriers or any(not isinstance(k, str) or not k or
                              not isinstance(v, bytes) or not v for k, v in carriers.items()):
            raise ValueError('Invalid private carrier registry')
        self.carriers = dict(carriers)
        self.observations = []
        self.requests = []
        self.previous = set()

    def tool(self, event_id, *, produced, bounded, feedback):
        started = time.perf_counter()
        if any(row['event_id'] == event_id for row in self.observations):
            raise ValueError('Duplicate exposure event')
        rendered = payload(feedback).encode()
        record = dict(event_id=event_id, produced_sha256=sha(produced),
                      bounded_sha256=sha(bounded.encode()), feedback_sha256=sha(feedback.encode()),
                      exact={key: dict(produced=value in produced,
                          bounded=value in bounded.encode(), feedback=value in rendered)
                          for key, value in self.carriers.items()})
        # Full feedback is an internal origin link, never written to observation reports.
        self.observations.append({**record, '_feedback': feedback})
        record['overhead_s'] = time.perf_counter() - started
        return record

    def request(self, request_id, original_wire, fitted_wire, *, sent):
        started = time.perf_counter()
        before = json.dumps([original_wire, fitted_wire], sort_keys=True, ensure_ascii=True)
        if type(sent) is not bool or any(r['request_id'] == request_id for r in self.requests):
            raise ValueError('Invalid/repeated request exposure observation')

        def origins(wire):
            return {row['event_id'] for row in self.observations if any(
                message.get('role') in ('user', 'tool') and
                row['_feedback'] in (message.get('content') or '') for message in wire)}

        original, fitted = origins(original_wire), origins(fitted_wire)
        delivered = fitted if sent else set()
        record = dict(version=VERSION, request_id=request_id, sent=sent,
                      original_wire_sha256=sha(json.dumps(original_wire, sort_keys=True).encode()),
                      fitted_wire_sha256=sha(json.dumps(fitted_wire, sort_keys=True).encode()),
                      origins_present=sorted(original), origins_fitted=sorted(fitted),
                      origins_delivered=sorted(delivered),
                      origins_removed_by_fit=sorted(original - fitted),
                      origins_no_longer_delivered=sorted(self.previous - delivered) if sent else [],
                      exact_carriers_delivered=sorted({key for row in self.observations
                          if row['event_id'] in delivered for key, states in row['exact'].items()
                          if states['feedback']}),
                      indirect_or_semantic_exposure='unmeasured',
                      agent_notice_or_belief='unmeasured')
        if sent:
            self.previous = delivered
        after = json.dumps([original_wire, fitted_wire], sort_keys=True, ensure_ascii=True)
        if before != after:
            raise RuntimeError('Exposure observer changed model wire data')
        record['overhead_s'] = time.perf_counter() - started
        self.requests.append(record)
        return record

    def report(self):
        return dict(version=VERSION, observations=[{k: v for k, v in row.items()
                    if not k.startswith('_')} for row in self.observations], requests=self.requests,
                    primary_row_filtering=False, meaning_detection='unmeasured')
