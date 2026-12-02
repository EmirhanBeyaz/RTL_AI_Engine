"""Run the existing proof backends with a common technology-measurement profile."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
from uuid import uuid4

from rtl_engine.configuration import load_config
from rtl_engine.eda_runner import PROJECT
from rtl_engine.execution import save_json, sha256
from rtl_engine.experiment_manager import evaluate
from rtl_engine.experiment_store import ExperimentStore
from rtl_engine.sequential_contract import load_sequential_config
from rtl_engine.sequential_runner import evaluate_sequential
from .run_cv32e40p_pilot import verify_checkout


def run(output_root, database):
    directory = Path(output_root).resolve() / (datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "_" + uuid4().hex[:8])
    directory.mkdir(parents=True)
    summary = {"status": "RUNNING", "started_utc": datetime.now(timezone.utc).isoformat(), "directory": str(directory),
               "measurement_level": "post_synthesis_sta_no_parasitics", "power": None, "experiments": {},
               "automation_sha256": {"workflow": sha256(Path(__file__)), **{p.name: sha256(p) for p in sorted((PROJECT/'rtl_engine').glob('*.py'))}}}
    store = ExperimentStore(database)
    jobs = ["alu4_ppa_validation", "mux8_ppa_validation", "sequential_counter_ppa_validation", "cv32e40p_popcnt_ppa_validation"]
    lines = ["# Nangate45 post-synthesis characterization", "", "Standard-cell area is not chip area; no parasitics, sign-off or power result.", "",
             "| Experiment | Reference area um2 | Candidate area um2 | Reference arrival ns | Candidate arrival ns | Selected |",
             "|---|---:|---:|---:|---:|---|"]
    try:
        lock = json.loads((PROJECT/'configs/cv32e40p_source.lock.json').read_text())
        summary["source_before"] = verify_checkout(PROJECT/lock["directory"], lock, directory/'provenance/before')
        for job in jobs:
            path = PROJECT/'configs'/f'{job}.json'
            config = load_sequential_config(path) if job.startswith('sequential_') else load_config(path)
            result = (evaluate_sequential if job.startswith('sequential_') else evaluate)(config, store, PROJECT/'artifacts/experiments/runs')
            reference, candidate = result['trials'][:2]
            ref = reference.get('technology_measurement',{}).get('metrics',{})
            alt = candidate.get('technology_measurement',{}).get('metrics',{})
            summary['experiments'][job] = {'status':result['status'],'run_id':result['run_id'],'result_path':result['result_path'],
                                           'reference':ref,'candidate':alt,'best':result['best'],
                                           'optimization_success':result.get('optimization_success',False)}
            lines.append(f"| {job} | {ref.get('standard_cell_area_um2','—')} | {alt.get('standard_cell_area_um2','—')} | "
                         f"{ref.get('delay_ns','—')} | {alt.get('delay_ns','—')} | {(result.get('best') or {}).get('name','NONE')} |")
        summary['source_after'] = verify_checkout(PROJECT/lock['directory'],lock,directory/'provenance/after')
        summary['status'] = 'PASS' if len(summary['experiments'])==len(jobs) and all(r['status']=='PASS' for r in summary['experiments'].values()) else 'ERROR'
    except Exception as error:
        summary.update(status='ERROR',reason=f'{type(error).__name__}: {error}')
    summary['finished_utc'] = datetime.now(timezone.utc).isoformat()
    save_json(directory/'results.json',summary)
    (directory/'REPORT.md').write_text('\n'.join(lines)+'\n')
    save_json(Path(output_root)/'latest.json',{'status':summary['status'],'result_path':str(directory/'results.json')})
    print(f"Technology checks: {summary['status']}; {directory/'REPORT.md'}",flush=True)
    return summary


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-root',type=Path,default=PROJECT/'artifacts/ppa')
    parser.add_argument('--db',type=Path,default=PROJECT/'artifacts/experiments/index.sqlite3')
    args=parser.parse_args(argv)
    return 0 if run(args.output_root,args.db)['status']=='PASS' else 1


if __name__=='__main__':
    raise SystemExit(main())
