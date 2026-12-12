from contextlib import nullcontext
from functools import partial
from pathlib import Path
import json
import pandas as pd
from psychopy import core
from psyflow import (BlockUnit,StimBank,StimUnit,SubInfo,TaskSettings,context_from_config,
    initialize_exp,initialize_triggers,load_config,parse_task_run_options,runtime_context)
from src import run_trial,build_beats,SequenceRecord,sequence_metrics

from src.utils import validate_protocol

MODES=('human','qa','sim')
DEFAULT_CONFIG_BY_MODE={'human':'config/config.yaml','qa':'config/config_qa.yaml','sim':'config/config_scripted_sim.yaml'}


def run(options):
    task_root=Path(__file__).resolve().parent
    cfg=load_config(str(options.config_path))
    validate_protocol(cfg['raw'],options.mode)
    ctx=context_from_config(task_dir=task_root,config=cfg,mode=options.mode) if options.mode in ('qa','sim') else None
    with runtime_context(ctx) if ctx else nullcontext():
        subject={'subject_id':'qa116' if options.mode=='qa' else 'sim116'} if ctx else SubInfo(cfg['subform_config']).collect()
        settings=TaskSettings.from_dict(cfg['task_config'])
        settings.add_subinfo(subject)
        settings.run_mode=options.mode
        settings.synthetic_fixture=ctx is not None
        settings.block_seed=[int(settings.overall_seed)+i for i in range(settings.total_blocks)]
        if ctx:
            ctx.output_dir.mkdir(parents=True,exist_ok=True)
            settings.save_path=str(ctx.output_dir)
            settings.res_file=str(ctx.output_dir/('qa_trace.csv' if options.mode=='qa' else 'sim_trace.csv'))
            settings.log_file=str(ctx.output_dir/'psychopy.log')
            settings.json_file=str(ctx.output_dir/'settings.json')
        settings.triggers=cfg['trigger_config']
        trigger_runtime=initialize_triggers(mock=True) if ctx else initialize_triggers(cfg)
        win,kb=initialize_exp(settings)
        stim_bank=StimBank(win,cfg['stim_config']).preload_all()
        settings.save_to_json()
        trigger_runtime.send(settings.triggers['experiment_start'])
        StimUnit('instruction',win,kb,runtime=trigger_runtime).add_stim(stim_bank.get('instruction')).wait_and_continue(keys=[settings.continue_key])
        rows,summaries=[],[]
        counts=[int(settings.practice_beats)]+[int(settings.main_beats)]*int(settings.main_blocks)
        for block_idx,n_beats in enumerate(counts):
            practice=block_idx==0
            block_id='practice' if practice else f'main_{block_idx}'
            start_id='practice_start' if practice else 'block_start'
            StimUnit(start_id,win,kb,runtime=trigger_runtime).add_stim(stim_bank.get_and_format(start_id,
                n_beats=n_beats,block_number=block_idx,main_blocks=settings.main_blocks)).wait_and_continue(keys=[settings.continue_key])
            record=SequenceRecord()
            block=BlockUnit(block_id=block_id,block_idx=block_idx,settings=settings,window=win,keyboard=kb,
                seed=settings.block_seed[block_idx],n_trials=n_beats)
            block.generate_conditions(func=build_beats,condition_labels=settings.conditions,
                is_practice=practice,beat_period_s=float(settings.beat_period))
            trigger_runtime.send(settings.triggers['block_start'])
            block.run_trial(partial(run_trial,stim_bank=stim_bank,trigger_runtime=trigger_runtime,
                record=record,block_id=block_id,block_idx=block_idx))
            summary=dict(block_id=block_id,is_practice=practice,**sequence_metrics(record.sequence))
            block.results[-1]['block_summary']=json.dumps(summary,ensure_ascii=False)
            block.to_dict(rows)
            summaries.append(summary)
            trigger_runtime.send(settings.triggers['block_end'])
        path=Path(settings.res_file)
        path.parent.mkdir(parents=True,exist_ok=True)
        pd.DataFrame(rows).to_csv(path,index=False)
        path.with_name(path.stem+'_summary.json').write_text(json.dumps(summaries,ensure_ascii=False,indent=2),encoding='utf-8')
        StimUnit('good_bye',win,kb,runtime=trigger_runtime).add_stim(stim_bank.get('good_bye')).wait_and_continue(keys=[settings.continue_key])
        trigger_runtime.send(settings.triggers['experiment_end'])
        trigger_runtime.close()
        win.close()
        core.quit()


def main():
    run(parse_task_run_options(task_root=Path(__file__).resolve().parent,description='Random Number Generation Task',
        default_config_by_mode=DEFAULT_CONFIG_BY_MODE,modes=MODES))


if __name__=='__main__':
    main()
