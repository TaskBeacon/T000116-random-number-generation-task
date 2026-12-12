"""One full, fixed-duration visual metronome beat; first valid digit only."""
from psyflow import StimUnit, next_trial_id, set_trial_context


def run_trial(win,kb,settings,condition,stim_bank,trigger_runtime,record,block_id=None,block_idx=None):
    trial_id=next_trial_id()
    plan=condition.to_dict()
    unit=StimUnit('generation',win,kb,runtime=trigger_runtime).add_stim(stim_bank.get(condition.cue_id))
    set_trial_context(unit,trial_id=trial_id,phase='generation',deadline_s=condition.beat_period_s,
        valid_keys=settings.key_list,block_id=block_id,condition_id=condition.condition_id,
        task_factors=plan,stim_id=condition.cue_id)
    unit.capture_response(keys=settings.key_list,duration=condition.beat_period_s,
        terminate_on_response=False,onset_trigger=settings.triggers['generation_onset'],
        response_trigger={k:settings.triggers['digit_'+k] for k in settings.key_list},
        timeout_trigger=settings.triggers['missed_beat'])
    response=unit.get_state('response',None)
    data=dict(trial_id=trial_id,block_id=block_id,block_idx=block_idx,condition=condition.condition_id,
        subject_id=settings.subject_id,run_mode=settings.run_mode,synthetic_fixture=settings.synthetic_fixture,
        schedule_seed=settings.block_seed[block_idx],
        **record.record(int(response) if response is not None else None,
            float(unit.get_state('flip_time')),condition,float(unit.get_state('duration'))),
        timing_clock='psychopy_flip_monotonic',
        response_time_monotonic_s=(float(unit.get_state('flip_time'))+float(unit.get_state('rt'))
                                   if response is not None else None))
    unit.to_dict(data)
    return data
