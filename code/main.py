"""Run Groq/LangGraph agent from repository root. Outputs are staged until all rows exist."""
import argparse,csv,json,os,sys
from pathlib import Path
from collections import defaultdict
from datetime import datetime,timezone
from marketing_agent import Agent,GroqModels,COLS,dumps,checks
from evidence import Evidence
from optimizer import allocation_map,cents

def write_json(path,data):
    tmp=path.with_suffix(path.suffix+'.tmp');tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8');tmp.replace(path)

def reports(records,folder):
    lines=['# Agent evaluation','', 'Hybrid structural checks and model-based review; not official scoring.','', '| Case | Verdict | Issues |','|---|---|---|']
    counts=defaultdict(lambda: [0,0,0,0]); prices={'openai/gpt-oss-120b':(0.15,0.60),'qwen/qwen3.8-27b':(0.80,4.00)}
    for r in records:
        issue='; '.join(r.get('errors',[])).replace('|','/').replace('\n',' ')
        lines.append(f"| {r['case_id']} | {r['verdict']} | {issue or 'None reported'} |")
        for c in r.get('model_calls',[]):
            x=counts[c['model']];x[0]+=1
            if c.get('input_tokens') is None or c.get('output_tokens') is None:x[3]+=1
            else:x[1]+=c['input_tokens'];x[2]+=c['output_tokens']
    (folder/'evaluation.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    usage=['# Token usage and estimated cost','',f'Requests: {len(records)}','', '| Provider / model | API attempts | Input tokens | Output tokens | Attempts with unknown usage | Estimated USD |','|---|---:|---:|---:|---:|---:|']; total=0; unknown=False
    for model,(calls,i,o,missing) in sorted(counts.items()):
        cost=(i*prices[model][0]+o*prices[model][1])/1e6 if model in prices else None
        if cost is None:unknown=True
        else:total+=cost
        usage.append(f'| Groq / {model} | {calls} | {i} | {o} | {missing} | '+(f'{cost:.6f}' if cost is not None else 'unknown')+' |')
    n=max(1,len(records));tokens=sum(x[1]+x[2] for x in counts.values());missing=sum(x[3] for x in counts.values())
    usage.extend(['',f'Total recorded tokens: {tokens}',f'Average recorded tokens/request: {tokens/n:.2f}',f'Estimated known cost: ${total:.6f}',f'Estimated known cost/request: ${total/n:.6f}',f'Unknown usage attempts: {missing}; unknown model pricing: {unknown}.','Pricing uses public on-demand list rates, without cached-input discounts. Failed API requests may have unreported usage. Vision cache hits incur no new model call; use a fresh run folder for full-run accounting.'])
    (folder/'usage_report.md').write_text('\n'.join(usage)+'\n',encoding='utf-8')

def main():
    from dotenv import load_dotenv
    root=Path(__file__).resolve().parents[1];load_dotenv(root/'.env')
    p=argparse.ArgumentParser();g=p.add_mutually_exclusive_group(required=True);g.add_argument('--case');g.add_argument('--samples',action='store_true');g.add_argument('--all',action='store_true');p.add_argument('--dataset',type=Path,default=root/'dataset');p.add_argument('--run-dir',type=Path);p.add_argument('--no-vision',action='store_true');p.add_argument('--resume',action='store_true');a=p.parse_args()
    if not os.getenv('GROQ_API_KEY'):p.error('Set GROQ_API_KEY in CMD or repository .env')
    tag=datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_%f');folder=(a.run_dir or root/'code'/'runs'/tag).resolve();folder.mkdir(parents=True,exist_ok=True);traces=folder/'traces';traces.mkdir(exist_ok=True)
    engine=Evidence(a.dataset);models=GroqModels();graph=Agent(engine,models,folder/'media_cache',not a.no_vision).graph()
    if a.case: ids=[a.case]
    else:
        file=a.dataset/('sample_marketing_requests.csv' if a.samples else 'marketing_requests.csv')
        with file.open(encoding='utf-8-sig',newline='') as f:ids=[r['case_id'] for r in csv.DictReader(f)]
    manifest={'case_ids':ids,'text_model':models.text,'vision_model':models.vision,'vision_enabled':not a.no_vision,'dataset':str(a.dataset.resolve())}
    mf=folder/'manifest.json'
    if mf.exists():
        if not a.resume or json.loads(mf.read_text(encoding='utf-8'))!=manifest:p.error('Run folder already exists or resume configuration differs')
    else:write_json(mf,manifest)
    records=[]
    try:
        for i,cid in enumerate(ids,1):
            path=traces/(cid+'.json');models.calls=[]
            if a.resume and path.exists():r=json.loads(path.read_text(encoding='utf-8'))
            else:
                try:
                    s=graph.invoke({'case_id':cid});r={'case_id':cid,'verdict':'fail' if s['errors'] else 'pass','errors':s['errors'],'state':s,'plan':s['plan'],'model_calls':models.calls}
                except Exception as exc:
                    r={'case_id':cid,'verdict':'error','errors':[type(exc).__name__+': '+str(exc).replace(os.getenv('GROQ_API_KEY','__none__'),'[redacted]')[:500]],'model_calls':models.calls}
                write_json(path,r)
            records.append(r);print(f'[{i}/{len(ids)}] {cid}: {r["verdict"]}',file=sys.stderr,flush=True)
    finally:engine.close();reports(records,folder)
    if a.samples:
        with (a.dataset/'sample_output.csv').open(encoding='utf-8-sig',newline='') as f:expected={r['case_id']:r for r in csv.DictReader(f)}
        match=sum(bool(r.get('plan')) and allocation_map(r['plan']['allocations_json'])==allocation_map(json.loads(expected[r['case_id']]['allocations_json'])) and cents(r['plan']['unallocated_budget_usd'])==cents(expected[r['case_id']]['unallocated_budget_usd']) for r in records)
        print(f'Sample allocation matches: {match}/{len(ids)}',file=sys.stderr)
    if a.case and records[0].get('plan'):print(json.dumps(records[0]['plan'],ensure_ascii=False,indent=2))
    # Never present missing cases or known failed checks as a finished submission.
    if all(r.get('plan') for r in records):
        target=folder/'draft_output.csv'
        with target.open('w',encoding='utf-8',newline='') as f:
            w=csv.DictWriter(f,fieldnames=COLS);w.writeheader()
            for r in records:w.writerow({k:dumps(v) if k.endswith('_json') else v for k,v in r['plan'].items()})
        if a.all and len(records)==500 and all(r['verdict']=='pass' for r in records):
            import shutil
            shutil.copyfile(target,root/'output.csv');print('Created output.csv; review traces and reports before submission.',file=sys.stderr)
    print('Run folder: '+str(folder),file=sys.stderr)
    if any(r['verdict']!='pass' for r in records):sys.exit(1)
if __name__=='__main__':main()
