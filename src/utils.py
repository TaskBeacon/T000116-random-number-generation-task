"""Pure beat plans and descriptive sequence statistics; no runtime timing control."""
from dataclasses import dataclass, asdict
from collections import Counter
from math import log2


def validate_protocol(raw, mode):
    """Reject shortened profiles in human mode before participant registration."""
    task = raw['task']
    synthetic = mode in ('qa', 'sim')
    if mode not in ('human', 'qa', 'sim') or set(raw).intersection({'qa','sim'}) != ({mode} if synthetic else set()):
        raise ValueError('Wrong configuration for the selected run mode')
    if not synthetic and ('responder' in raw or task.get('synthetic_fixture')):
        raise ValueError('Human collection cannot use a test fixture')
    counts = (task['practice_beats'], task['main_blocks'], task['main_beats'], task['total_trials'])
    if counts != ((4,2,6,16) if synthetic else (10,2,100,210)) or task['total_blocks'] != 3:
        raise ValueError('Unexpected practice or main beat counts')
    if (task['conditions'] != ['paced_rng'] or task.get('condition_weights') is not None
            or raw['timing']['beat_period'] != 1 or task['overall_seed'] != 116031
            or task['seed_mode'] != 'same_across_sub' or task['continue_key'] != 'space'
            or task['key_list'] != list('0123456789')):
        raise ValueError('Unexpected beat sequence, keys or pacing')
    for name,fill in [('filled','#242424'),('hollow','white')]:
        cue=raw['stimuli'][name]
        if (cue['type'],cue['radius'],cue['pos'],cue['lineWidth'],cue['lineColor'],cue['fillColor']) != (
                'circle',36,[0,0],5,'#242424',fill):
            raise ValueError('Unexpected metronome geometry or contrast')


@dataclass(frozen=True)
class BeatPlan:
    condition_id: str
    beat_index: int
    is_practice: bool
    cue_id: str
    nominal_onset_s: float
    beat_period_s: float

    def to_dict(self):
        return asdict(self)


def build_beats(n_trials, condition_labels, seed=None, *, is_practice=False, beat_period_s=1.0):
    return [BeatPlan(condition_labels[0],i+1,is_practice,'filled' if i%2==0 else 'hollow',
                     i*beat_period_s,beat_period_s) for i in range(n_trials)]


def sequence_metrics(sequence):
    """None retains a missed beat. All adjacency is consecutive-beat, no wrap."""
    if any(x is not None and (not isinstance(x,int) or isinstance(x,bool) or not 0<=x<=9) for x in sequence):
        raise ValueError('Expected digit integers 0..9 or None')
    valid = [x for x in sequence if x is not None]
    n = len(valid)
    freq = [valid.count(d) for d in range(10)]
    pairs = [(a,b) for a,b in zip(sequence,sequence[1:]) if a is not None and b is not None]
    matrix = [[0]*10 for _ in range(10)]
    for a,b in pairs:
        matrix[a][b] += 1
    h = -sum((f/n)*log2(f/n) for f in freq if f) if n else None
    gaps_beat, gaps_valid = [],[]
    last, valid_index = {},0
    for i,d in enumerate(sequence):
        if d is None:
            continue
        if d in last:
            gaps_beat.append(i-last[d][0])
            gaps_valid.append(valid_index-last[d][1])
        last[d] = (i,valid_index)
        valid_index += 1
    count = len(pairs)
    asc = sum(b-a==1 for a,b in pairs)
    desc = sum(b-a==-1 for a,b in pairs)
    repeats = sum(a==b for a,b in pairs)
    return dict(scheduled_beats=len(sequence),valid_responses=n,missed_beats=len(sequence)-n,
        missed_proportion=(len(sequence)-n)/len(sequence) if sequence else None,
        digit_frequencies=freq,entropy_bits=h,redundancy_pct=100*(1-h/log2(10)) if h is not None else None,
        eligible_paced_pairs=count,ascending_count=asc,descending_count=desc,immediate_repeat_count=repeats,
        ascending_proportion=asc/count if count else None,descending_proportion=desc/count if count else None,
        counting_proportion=(asc+desc)/count if count else None,immediate_repeat_proportion=repeats/count if count else None,
        transition_counts=matrix,
        transition_probabilities=[[x/sum(row) for x in row] if sum(row) else [None]*10 for row in matrix],
        first_order_difference_counts={str(d):sum(b-a==d for a,b in pairs) for d in range(-9,10)},
        repetition_gap_beats=gaps_beat,repetition_gap_valid_responses=gaps_valid,
        repetition_gap_beats_histogram={str(k):v for k,v in sorted(Counter(gaps_beat).items())},
        repetition_gap_valid_histogram={str(k):v for k,v in sorted(Counter(gaps_valid).items())},
        mean_repetition_gap_beats=sum(gaps_beat)/len(gaps_beat) if gaps_beat else None,
        mean_repetition_gap_valid=sum(gaps_valid)/len(gaps_valid) if gaps_valid else None)


class SequenceRecord:
    """Task-specific block history, not a runtime scheduler."""
    def __init__(self):
        self.sequence=[]
        self.onsets=[]

    def record(self, digit, onset_s, plan, actual_period_s):
        previous = self.sequence[-1] if self.sequence else None
        prior = [i for i,x in enumerate(self.sequence) if digit is not None and x==digit]
        valid_prior = [x for x in self.sequence if x is not None]
        valid_last = max((i for i,x in enumerate(valid_prior) if x==digit),default=None) if digit is not None else None
        eligible = previous is not None and digit is not None
        gap = len(self.sequence)-prior[-1] if prior else None
        valid_gap = len(valid_prior)-valid_last if valid_last is not None else None
        first_onset = self.onsets[0] if self.onsets else onset_s
        interval = onset_s-self.onsets[-1] if self.onsets else None
        relative = onset_s-first_onset
        planned_actual = len(self.sequence)*actual_period_s
        self.sequence.append(digit)
        self.onsets.append(onset_s)
        return dict(digit=digit,missed_beat=digit is None,outcome='missed_beat' if digit is None else 'generated',
            previous_beat_digit=previous,eligible_paced_pair=eligible,
            ascending_pair=bool(eligible and digit-previous==1),descending_pair=bool(eligible and digit-previous==-1),
            immediate_repeat=bool(eligible and digit==previous),
            repetition_gap_beats=gap,repetition_gap_valid_responses=valid_gap,
            actual_onset_relative_s=relative,actual_interbeat_interval_s=interval,
            scheduled_onset_runtime_s=planned_actual,onset_drift_s=relative-planned_actual,
            cadence_error_s=interval-actual_period_s if interval is not None else None,
            runtime_window_s=actual_period_s,**plan.to_dict())
