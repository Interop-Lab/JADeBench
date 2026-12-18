#!/usr/bin/env python3
"""Blinded four-dimension API judge with a frozen repeat count.

No system labels or deterministic scores enter model context. References remain
offline. Raw completions/usage are preserved; all planned validated calls are
required for a per-output score. Human calibration is a separate experiment.
"""
import argparse
import hashlib
import json
import os
import random
import re
import statistics
import sys
import time
import threading
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PAPER = ROOT / 'AgentDeobfBench__Benchmarking_JavaScript_Deobfuscation_Agents_on_Real_World_Code_and_Modern_Obfuscation'
PROMPT = Path(__file__).parent / 'config/llm_judge_v2_prompt.txt'
DIMS = ('identifier_naming','code_style','ast_structure','cyclomatic_complexity')
POLICY = 'reference-assisted-four-dimensions-five-means-v2'

class ProviderQuotaExceeded(RuntimeError):
    """Recognized provider quota failure, without exposing response bodies."""
    pass

def digest(value):
    return hashlib.sha256(value.encode('utf-8')).hexdigest()

def read_jsonl(path):
    return [json.loads(s) for s in path.read_text().splitlines() if s.strip()]

def read_frozen_files(record):
    moved = {
        ROOT/'codenet_sample_results/codenet': ROOT/'论文结果/jAbench_VS_CodeNet/codenet_results',
        ROOT/'codenet_sample_results/JAbench': ROOT/'论文结果/jAbench_VS_CodeNet/JAbench_results',
        ROOT/'jsob': ROOT/'论文结果/JS-OB反混淆结果',
        ROOT/'vm': ROOT/'论文结果/VM反混淆结果',
    }
    files = {}
    for role, original in record['files'].items():
        path = Path(original)
        if not path.exists():
            for old_root, new_root in moved.items():
                if path.is_relative_to(old_root):
                    path = new_root/path.relative_to(old_root)
                    break
        files[role] = path.read_text()
    if {role:digest(source) for role,source in files.items()} != record['sha256']:
        raise ValueError('input changed after frozen plan')
    return files

def load_config(path):
    config = json.loads(path.read_text())
    if 'api_key' in config:
        key = config['api_key']
    else:
        env = config.get('api_key_env','OPENAI_API_KEY')
        # Compatibility with this repository's historical config loader. Never
        # log the field: some historical api_key_env fields contain literal keys.
        key = os.environ.get(env) if re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*',env) else env
    if not isinstance(key,str) or not key.strip():
        raise ValueError('No configured API credential (value not logged)')
    config['api_key'] = key
    return config

def validate(value, files):
    if not isinstance(value,dict) or set(value) != {'dimensions','summary'}:
        raise ValueError('wrong output keys')
    if not isinstance(value['summary'],str) or not value['summary'].strip():
        raise ValueError('missing summary')
    if not isinstance(value['dimensions'],dict) or set(value['dimensions']) != set(DIMS):
        raise ValueError('wrong dimensions')
    for name in DIMS:
        dim = value['dimensions'][name]
        if not isinstance(dim,dict) or set(dim) != {'score','explanation','evidence'}:
            raise ValueError('wrong dimension fields')
        if type(dim['score']) is not int or not 1 <= dim['score'] <= 10:
            raise ValueError('score outside 1-10')
        if not isinstance(dim['explanation'],str) or not dim['explanation'].strip():
            raise ValueError('missing explanation')
        if not isinstance(dim['evidence'],list) or not 1 <= len(dim['evidence']) <= 3:
            raise ValueError('invalid evidence count')
        for item in dim['evidence']:
            if not isinstance(item,dict) or set(item) != {'file','line','quote'}:
                raise ValueError('wrong evidence fields')
            filename, line, quote = item['file'],item['line'],item['quote']
            if filename not in files or type(line) is not int or line < 1:
                raise ValueError('invalid evidence file/line')
            lines = files[filename].splitlines()
            if line > len(lines) or not isinstance(quote,str) or not quote or len(quote)>120 or quote not in lines[line-1]:
                raise ValueError('evidence quote does not match cited source line')
    return value

def aggregate(values, repeats=5):
    if len(values)!=repeats:
        raise ValueError(f'{repeats} valid independent judgments required')
    means = {d:statistics.mean(v['dimensions'][d]['score'] for v in values) for d in DIMS}
    totals = [sum(v['dimensions'][d]['score'] for d in DIMS) for v in values]
    return {'dimension_means':means,'overall':sum(means.values()),
            'textual':means[DIMS[0]]+means[DIMS[1]],
            'structural':means[DIMS[2]]+means[DIMS[3]],
            'repeat_totals':totals,'repeat_sd':statistics.stdev(totals) if len(totals)>1 else None}

def parse_response(content):
    """Remove only a complete JSON fence, never extract or repair ratings."""
    content=content.strip()
    fence=re.fullmatch(r'```(?:json)?\s*\n(.*?)\n```',content,re.DOTALL)
    return json.loads(fence.group(1) if fence else content)

def canonicalize_evidence(value,files):
    """Unambiguous representation normalization; never change a rating.

    Preserve raw output and each adjustment. An incorrect line may only be
    aligned when the EXACT quoted snippet occurs on one unique line of the
    same file. No fuzzy matches, quote repairs, or invented evidence.
    """
    value=json.loads(json.dumps(value)); changes=[]
    if not isinstance(value,dict) or not isinstance(value.get('dimensions'),dict):
        return value,changes
    for name,dim in (value.get('dimensions') or {}).items():
        if not isinstance(dim,dict):continue
        evidence=dim.get('evidence')
        if isinstance(evidence,dict):
            evidence=[evidence];dim['evidence']=evidence
            changes.append({'dimension':name,'change':'single evidence object to array'})
        if not isinstance(evidence,list):continue
        for item in evidence:
            if not isinstance(item,dict):continue
            line=item.get('line');quote=item.get('quote');filename=item.get('file')
            if isinstance(line,str) and line.isdigit():
                item['line']=int(line);line=int(line)
                changes.append({'dimension':name,'change':'decimal line string to integer'})
            if filename not in files or not isinstance(quote,str) or not quote or type(line) is not int:continue
            if '\n' in quote and files[filename].count(quote)==1:
                # Verify the ENTIRE contiguous original span before displaying
                # a single-line excerpt; never match a synthesized/fuzzy span.
                offset=files[filename].index(quote)
                start_line=files[filename][:offset].count('\n')+1
                parts=quote.splitlines()
                nonempty=next((i for i,s in enumerate(parts) if s.strip()),None)
                if nonempty is not None:
                    changes.append({'dimension':name,'change':'display line excerpt of verified full multiline span',
                                    'original_line':line,'verified_line':start_line+nonempty})
                    item['line']=start_line+nonempty;line=item['line']
                    quote=parts[nonempty][:40];item['quote']=quote
            lines=files[filename].splitlines()
            verified=1<=line<=len(lines) and quote in lines[line-1]
            if not verified:
                matches=[i+1 for i,text in enumerate(lines) if quote in text]
                if len(matches)==1:
                    changes.append({'dimension':name,'change':'unique exact quote line alignment','original_line':line,'verified_line':matches[0]})
                    item['line']=matches[0];verified=True
            if verified and len(quote)>120:
                changes.append({'dimension':name,'change':'display excerpt of verified full exact quote','original_quote_length':len(quote)})
                item['quote']=quote[:40]
    return value,changes

def prepare(args):
    if args.source_data:
        return prepare_from_source_data(args)
    if args.rq == 'rq1':
        return prepare_rq1(args)
    sys.path.insert(0,str(PAPER/'figures'))
    from analyze_latest_results import protected as resolve_protected
    args.out.mkdir(parents=True,exist_ok=True)
    (args.out/'inputs').mkdir(exist_ok=True)
    source_data = json.loads((PAPER/'figures/latest_rq_data.json').read_text())
    data = ({'JSO/full':source_data['rq2']['data'],'VM-L1':source_data['rq2']['vm_data']}
            if args.rq == 'rqall' else source_data['rq3']['data'])
    shared = (set.union if args.rq == 'rqall' else set.intersection)(*(set(r['subject_id'] for r in rows) for family in data.values() for rows in family.values()))
    subjects = sorted(shared,key=lambda sid:digest('judge-v2-preregistered-20260927:'+sid))[:args.subjects]
    manifest = {r['subject_id']:r for r in read_jsonl(ROOT/'artifacts/corpus/manifest.jsonl')}
    lookup, records = {}, []
    for family, systems in data.items():
        for system, system_rows in systems.items():
            for row in system_rows:
                if row['subject_id'] not in subjects: continue
                directory = Path(row['source']).parent
                if directory not in lookup:
                    lookup[directory] = {r['build_id']:r for r in read_jsonl(directory/'predictions.jsonl')}
                pred = lookup[directory][row['build_id']]
                candidate = (directory/pred['path'].replace('\\','/')).resolve()
                reference = (ROOT/'artifacts/corpus'/manifest[row['subject_id']]['bundle_path']).resolve()
                # Resolve the exact protected input through the frozen input
                # transcript, not through a potentially different build version.
                transcript = directory/'transcripts'/(row['build_id']+'.json')
                stem = Path(manifest[row['subject_id']]['bundle_path']).stem
                options = list((ROOT/'bench/jsob_corpus_full').glob(row['build_id']+'.*')) if family=='JSO/full' else list((ROOT/'bench/vm_corpus_l1_passed').glob(stem+'__L1.*'))
                options += list((ROOT/'artifacts/obfuscators/builds').rglob(row['build_id']+'.*'))
                protected_row = next(r for r in systems['Static GPT-sol'] if r['subject_id']==row['subject_id'])
                expected = protected_row['cost'].get('input_chars')
                contents = {p.read_text():p for p in options if p.is_file() and (expected is None or len(p.read_text())==expected)}
                if len(contents)!=1:
                    code = resolve_protected({'path':Path(protected_row['source'])},protected_row)
                    protected = (args.out/'inputs'/(digest(code)+'.js')).resolve()
                    if not protected.exists(): protected.write_text(code)
                else:
                    protected = next(iter(contents.values())).resolve()
                files = {'candidate.js':candidate,'reference.js':reference,'obfuscated.js':protected}
                text = {name:path.read_text() for name,path in files.items()}
                records.append({'id':digest(family+'|'+system+'|'+row['subject_id'])[:24],
                                'subject_id':row['subject_id'],'family':family,'system':system,
                                'files':{k:str(v) for k,v in files.items()},
                                'sha256':{k:digest(v) for k,v in text.items()},
                                'execution':row['execution'],'codebleu':row['similarity'],'rouge_l':row['rouge_l']})
    config = load_config(args.config)
    plan = {'policy':POLICY if args.repeats==5 else f'reference-assisted-four-dimensions-{args.repeats}-means-v2','seed':'judge-v2-preregistered-20260927','subjects':subjects,
            'selection':('Full union of frozen RQ2 family-specific populations; supports RQ2--RQ5 with explicit common sets' if args.rq == 'rqall' else 'SHA256 subject order; before seeing judge ratings; common 55-subject RQ3 population'),
            'model_requested':config['model'],'base_url':config['base_url'],
            'temperature':0,'repeats':args.repeats,'prompt_sha256':digest(PROMPT.read_text()),
            'source_presentation':'complete original lines with 1-based prefixes',
            'response_format':{'type':'json_object'},'thinking':config.get('thinking'),
            'max_request_bytes':args.max_request_bytes,'max_output_tokens':4096,
            'records':records,'human_validation':'not conducted','cross_family_judge':'not conducted'}
    args.out.mkdir(parents=True,exist_ok=True)
    path=args.out/'plan.json'
    if path.exists() and json.loads(path.read_text())!=plan:
        raise ValueError('existing frozen plan differs; choose another output directory')
    if not path.exists(): path.write_text(json.dumps(plan,indent=2))
    return plan,config

def prepare_from_source_data(args):
    """Freeze an explicit cohort with each system's exact archived input."""
    sys.path.insert(0,str(PAPER/'figures'))
    from analyze_latest_results import protected as resolve_protected
    source_data=json.loads(args.source_data.read_text())
    if args.rq!='rqall':
        raise ValueError('--source-data currently requires --rq rqall')
    families={'JSO/full':source_data['rq2']['data'],
              'VM-L1':source_data['rq2']['vm_data']}
    subjects=set(json.loads(args.subject_ids_file.read_text())) if args.subject_ids_file else set(source_data['policy']['ja_subject_ids'])
    args.out.mkdir(parents=True,exist_ok=True)
    inputs=args.out/'inputs';inputs.mkdir(exist_ok=True)
    manifest={r['subject_id']:r for r in read_jsonl(ROOT/'artifacts/corpus/manifest.jsonl')}
    records=[];missing=[];prediction_cache={}
    for family,systems in families.items():
        for system,rows in systems.items():
            for row in rows:
                sid=row['subject_id']
                if sid not in subjects:continue
                if row.get('candidate_path'):
                    candidate=Path(row['candidate_path']).resolve()
                else:
                    source_dir=Path(row['source']).parent
                    if source_dir not in prediction_cache:
                        prediction_cache[source_dir]={
                            (r['subject_id'],r['build_id']):r
                            for r in read_jsonl(source_dir/'predictions.jsonl')}
                    pred=prediction_cache[source_dir].get((sid,row['build_id']))
                    if not pred:
                        missing.append({'family':family,'system':system,'subject_id':sid,
                                        'reason':'candidate prediction missing'})
                        continue
                    candidate=(source_dir/pred['path']).resolve()
                if not candidate.is_file() or digest(candidate.read_text())!=row['candidate_sha256']:
                    missing.append({'family':family,'system':system,'subject_id':sid,
                                    'reason':'candidate missing or hash mismatch'})
                    continue
                reference=(ROOT/'artifacts/corpus'/manifest[sid]['bundle_path']).resolve()
                protected_provenance='recorded-input-resolved'
                try:
                    protected_code=resolve_protected({'path':Path(row['source'])},row)
                except (FileNotFoundError,ValueError):
                    if family=='JSO/full':
                        options=list((ROOT/'bench/jsob_corpus_full').glob(row['build_id']+'.*'))
                        options+=list((ROOT/'artifacts/obfuscators/builds').rglob(row['build_id']+'.*'))
                    else:
                        stem=Path(manifest[sid]['bundle_path']).stem
                        options=list((ROOT/'bench/vm_corpus_l1_passed').glob(stem+'__L1.*'))
                        options+=list((ROOT/'artifacts/obfuscators/builds').rglob(row['build_id']+'.*'))
                    options=[p for p in options if p.is_file()]
                    preferred=[p for p in options if '/bench/' in str(p)]
                    chosen=(preferred or options)
                    if not chosen:
                        missing.append({'family':family,'system':system,'subject_id':sid,
                                        'reason':'no canonical protected artifact'})
                        continue
                    protected_code=chosen[0].read_text()
                    protected_provenance='canonical-fallback:'+str(chosen[0])
                protected=(inputs/(digest(protected_code)+'.js')).resolve()
                if not protected.exists():protected.write_text(protected_code)
                files={'candidate.js':candidate,'reference.js':reference,'obfuscated.js':protected}
                texts={name:path.read_text() for name,path in files.items()}
                records.append({'id':digest(family+'|'+system+'|'+sid)[:24],
                    'subject_id':sid,'family':family,'system':system,
                    'files':{k:str(v) for k,v in files.items()},
                    'sha256':{k:digest(v) for k,v in texts.items()},
                    'protected_input_provenance':protected_provenance,
                    'recorded_input_chars':(row.get('cost') or {}).get('input_chars'),
                    'judge_input_chars':len(protected_code),
                    'execution':row['execution'],'codebleu':row['similarity'],
                    'rouge_l':row['rouge_l']})
    config=load_config(args.config)
    plan={'policy':POLICY if args.repeats==5 else f'reference-assisted-four-dimensions-{args.repeats}-means-v2',
          'seed':'judge-v2-explicit-80-20260928','subjects':sorted(subjects),
          'selection':'Explicit 80-subject automatic cohort; system-specific protected input checked against recorded length',
          'model_requested':config['model'],'base_url':config['base_url'],
          'temperature':0,'repeats':args.repeats,'prompt_sha256':digest(PROMPT.read_text()),
          'source_presentation':'complete original lines with 1-based prefixes',
          'response_format':{'type':'json_object'},'thinking':config.get('thinking'),
          'max_request_bytes':args.max_request_bytes,'max_output_tokens':4096,
          'records':records,'missing_inputs':missing,
          'human_validation':'not conducted','cross_family_judge':'not conducted'}
    path=args.out/'plan.json'
    if path.exists() and json.loads(path.read_text())!=plan:
        raise ValueError('existing frozen explicit-cohort plan differs; choose another output directory')
    if not path.exists():path.write_text(json.dumps(plan,indent=2))
    return plan,config

def prepare_rq1(args):
    """Freeze the two RQ1 corpora; compare models on shared subjects per corpus."""
    sys.path.insert(0,str(PAPER/'figures'))
    from analyze_latest_results import protected as resolve_protected
    matrix=json.loads((PAPER/'figures/latest_rq_data.json').read_text())['rq1']
    args.out.mkdir(parents=True,exist_ok=True)
    inputs=args.out/'inputs';inputs.mkdir(exist_ok=True)
    manifest={r['subject_id']:r for r in read_jsonl(ROOT/'artifacts/corpus/manifest.jsonl')}
    upstream={}
    for path in sorted((ROOT/'artifacts/corpus/codenet_ref/raw/upstream').glob('selected*.jsonl')):
        for row in read_jsonl(path):upstream.setdefault(row['filename'],[]).append(row['original'])
    records=[];subjects={};lookup={}
    for corpus in ('CodeNet','JADeBench'):
        data=matrix[corpus]
        shared=set.intersection(*(set(r['subject_id'] for r in data[n]) for n in ('GPT-sol','GLM')))
        subjects[corpus]=sorted(shared,key=lambda sid:digest('judge-v2-rq1-preregistered-20260927:'+sid))[:args.subjects]
        for system in ('GPT-sol','GLM'):
            if corpus=='CodeNet':
                directory=ROOT/'codenet_sample_results/codenet'/({'GPT-sol':'L0_gpt_sol_sample100','GLM':'L0_glm_5.2_sample100'}[system])
                predictions={r['subject_id'].split('::')[-1]:r for r in read_jsonl(directory/'predictions.jsonl')}
                build_directory=ROOT/'codenet_sample_results/codenet/L0_gpt_sol_sample100'
                builds={r['filename']:r for r in read_jsonl(build_directory/'builds.jsonl')}
            for row in data[system]:
                sid=row['subject_id']
                if sid not in subjects[corpus]:continue
                if corpus=='CodeNet':
                    pred=predictions[sid]
                    candidate=(directory/pred['path']).resolve()
                    sources={s for s in upstream[sid] if len(s)==builds[sid]['original_chars']}
                    if len(sources)!=1:raise ValueError('ambiguous CodeNet clean reference')
                    reference_text=next(iter(sources))
                    protected_text=(build_directory/'builds'/(sid+'.js')).read_text()
                    transcript=json.loads((directory/pred['transcript_path']).read_text())
                    messages=[m['content'] for m in transcript['messages'] if m.get('role')=='user' and '<obfuscated-javascript>\n' in m.get('content','')]
                    if len(messages)!=1:raise ValueError('missing unique CodeNet protected-input transcript')
                    actual=messages[0].split('<obfuscated-javascript>\n',1)[1].split('\n</obfuscated-javascript>',1)[0]
                    if actual!=protected_text:raise ValueError('CodeNet judge input differs from generation input')
                else:
                    directory=Path(row['source']).parent
                    if directory not in lookup:lookup[directory]={r['build_id']:r for r in read_jsonl(directory/'predictions.jsonl')}
                    pred=lookup[directory][row['build_id']]
                    candidate=(directory/pred['path'].replace('\\','/')).resolve()
                    reference_text=(ROOT/'artifacts/corpus'/manifest[sid]['bundle_path']).read_text()
                    protected_text=resolve_protected({'path':Path(row['source'])},row)
                files={'candidate.js':candidate}
                for role,code in [('reference.js',reference_text),('obfuscated.js',protected_text)]:
                    path=(inputs/(digest(code)+'.js')).resolve()
                    if not path.exists():path.write_text(code)
                    files[role]=path
                texts={k:p.read_text() for k,p in files.items()}
                records.append({'id':digest('rq1|'+corpus+'|'+system+'|'+sid)[:24],
                    'subject_id':sid,'project':row['project'],'family':corpus,'system':system,
                    'files':{k:str(v) for k,v in files.items()},'sha256':{k:digest(v) for k,v in texts.items()},
                    'execution':row['execution'],'codebleu':row['similarity'],'rouge_l':row['rouge_l']})
    for corpus in subjects:
        for sid in subjects[corpus]:
            pair=[r for r in records if r['family']==corpus and r['subject_id']==sid]
            if len(pair)!=2 or any(len({r['sha256'][role] for r in pair})!=1 for role in ('reference.js','obfuscated.js')):
                raise ValueError('RQ1 compared models do not share identical inputs/references')
    config=load_config(args.config)
    plan={'policy':POLICY if args.repeats==5 else f'reference-assisted-four-dimensions-{args.repeats}-means-v2','experiment':'RQ1','seed':'judge-v2-rq1-preregistered-20260927','subjects':subjects,
        'selection':'SHA256 order before RQ1 judge ratings; common eligible subjects within each corpus',
        'model_requested':config['model'],'base_url':config['base_url'],'temperature':0,'repeats':args.repeats,
        'prompt_sha256':digest(PROMPT.read_text()),'source_presentation':'complete original lines with 1-based prefixes',
        'response_format':{'type':'json_object'},'thinking':config.get('thinking'),
        'max_request_bytes':args.max_request_bytes,'max_output_tokens':4096,'records':records,
        'human_validation':'not conducted','cross_family_judge':'not conducted'}
    path=args.out/'plan.json'
    if path.exists() and json.loads(path.read_text())!=plan:raise ValueError('existing frozen RQ1 plan differs; choose another output directory')
    if not path.exists():path.write_text(json.dumps(plan,indent=2))
    return plan,config

def invoke(config, files, timeout):
    numbered={name:'\n'.join(f'{i}: {line}' for i,line in enumerate(text.splitlines(),1)) for name,text in files.items()}
    body={'model':config['model'],'temperature':0,'max_tokens':4096,'stream':False,
          'response_format':{'type':'json_object'},
          'messages':[{'role':'system','content':PROMPT.read_text()},
                      {'role':'user','content':json.dumps(numbered,ensure_ascii=False)}]}
    for parameter in ('thinking','reasoning','provider'):
        if config.get(parameter) is not None: body[parameter]=config[parameter]
    endpoint=config['base_url'].rstrip('/')+'/chat/completions'
    request=urllib.request.Request(endpoint,data=json.dumps(body).encode(),headers={
        'Content-Type':'application/json','Authorization':'Bearer '+config['api_key']},method='POST')
    started=time.monotonic()
    try:
        with urllib.request.urlopen(request,timeout=timeout) as response:
            raw=json.loads(response.read())
    except urllib.error.HTTPError as exc:
        # Do not log provider response bodies, which may echo credentials.
        if exc.code == 402:
            raise ProviderQuotaExceeded('HTTP status 402 payment required') from None
        if exc.code == 422:
            try:
                details=json.loads(exc.read())
                error=details.get('error') if isinstance(details,dict) else None
                if isinstance(error,dict) and error.get('code')=='MEMBER_QUOTA_EXCEEDED':
                    raise ProviderQuotaExceeded('MEMBER_QUOTA_EXCEEDED') from None
            except (ValueError,TypeError):
                pass
        raise RuntimeError('HTTP status '+str(exc.code)) from None
    choices=raw.get('choices') or []
    if not choices: raise ValueError('missing choices')
    content=choices[0]['message'].get('content') or ''
    value=None;error=None
    try:
        if choices[0].get('finish_reason')!='stop': raise ValueError('non-stop finish reason')
        parsed,normalizations=canonicalize_evidence(parse_response(content),files)
        value=validate(parsed,files)
    except (ValueError,KeyError,TypeError) as exc: error=str(exc)
    return {'value':value,'validation_error':error,'raw':raw,
            'evidence_normalizations':normalizations if value is not None else [],
            'elapsed_seconds':time.monotonic()-started}

def summarize(out,plan):
    rows=[]
    for record in plan['records']:
        runs=[]; missing=[]; reported_models=set()
        for index in range(plan['repeats']):
            path=out/'calls'/f"{record['id']}.{index+1}.json"
            value=json.loads(path.read_text()) if path.exists() else {}
            if (value.get('raw') or {}).get('model'):
                reported_models.add(value['raw']['model'])
            if value.get('value'): runs.append(value['value'])
            else: missing.append(index+1)
        row=dict(record, status='ok' if len(runs)==plan['repeats'] else 'unavailable', repeats_valid=len(runs),missing_repeats=missing)
        row['models_returned']=sorted(reported_models)
        if len({model.casefold() for model in reported_models})>1:
            row['status']='unavailable'
            row['error']='provider changed returned model within five repeats'
        if row['status']=='ok': row.update(aggregate(runs,plan['repeats']))
        rows.append(row)
    (out/'results.json').write_text(json.dumps(rows,indent=2))
    summary={}
    for family in sorted({r['family'] for r in rows}):
        systems={r['system'] for r in rows if r['family']==family}
        common=set.intersection(*(set(r['subject_id'] for r in rows if r['family']==family and r['system']==s and r['status']=='ok') for s in systems))
        summary[family]={'common_subjects':sorted(common),'systems':{}}
        for system in sorted(systems):
            all_rows=[r for r in rows if r['family']==family and r['system']==system]
            valid=[r for r in all_rows if r['status']=='ok']
            paired=[r for r in valid if r['subject_id'] in common]
            values=[r['overall'] for r in paired]
            ci=None
            if len(values)>1:
                rng=random.Random(20260927)
                draws=sorted(statistics.mean(rng.choices(values,k=len(values))) for _ in range(2000))
                ci=[draws[49],draws[1949]]
            summary[family]['systems'][system]={'planned':len(all_rows),'valid':len(valid),'paired_n':len(paired),
                'coverage':len(valid)/len(all_rows),'overall_mean':statistics.mean(values) if values else None,
                'subject_bootstrap_95_ci':ci,'mean_within_output_sd':statistics.mean(r['repeat_sd'] for r in paired if r['repeat_sd'] is not None) if any(r['repeat_sd'] is not None for r in paired) else None,
                'dimension_means':{d:statistics.mean(r['dimension_means'][d] for r in paired) if paired else None for d in DIMS}}
    (out/'summary.json').write_text(json.dumps(summary,indent=2))
    return rows,summary

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--config',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--subjects',type=int,default=10)
    p.add_argument('--source-data',type=Path,help='explicit uniform cohort JSON for rqall')
    p.add_argument('--subject-ids-file',type=Path,help='JSON list of subject IDs within --source-data')
    p.add_argument('--rq',choices=['rq1','rq3','rqall'],default='rq3')
    p.add_argument('--jobs',type=int,default=6)
    p.add_argument('--repeats',type=int,default=5)
    p.add_argument('--timeout',type=int,default=180)
    p.add_argument('--max-request-bytes',type=int,default=800000)
    p.add_argument('--limit-calls',type=int)
    p.add_argument('--only-record-id',help='run one frozen record ID for a provider preflight')
    p.add_argument('--only-record-ids-file',type=Path,help='JSON list of frozen record IDs to schedule')
    p.add_argument('--empty-only',action='store_true',help='schedule only deterministic empty-candidate slots; no API calls')
    p.add_argument('--prepare-only',action='store_true')
    p.add_argument('--summarize-only',action='store_true')
    p.add_argument('--retry-errors',action='store_true',help='retry only unavailable calls; never replace a valid rating')
    p.add_argument('--revalidate',action='store_true',help='reparse existing raw outputs without model calls')
    p.add_argument('--resume-frozen',action='store_true',help='reuse an existing plan after source relocation, checking every input hash')
    p.add_argument('--clone-frozen-plan',type=Path,help='create a new plan from frozen records with the current model and repeat count')
    args=p.parse_args()
    if not 1<=args.subjects<=(200 if args.rq=='rqall' else 100 if args.rq=='rq1' else 55) or args.jobs<1 or args.repeats<1: p.error('invalid subject/job/repeat count')
    if args.clone_frozen_plan:
        plan=json.loads(args.clone_frozen_plan.read_text())
        config=load_config(args.config)
        if plan['prompt_sha256']!=digest(PROMPT.read_text()) or plan['max_request_bytes']!=args.max_request_bytes:
            raise ValueError('source plan differs from current judge rubric or input bound')
        for record in plan['records']:
            read_frozen_files(record)
        plan.update(policy=POLICY if args.repeats==5 else f'reference-assisted-four-dimensions-{args.repeats}-means-v2',
                    model_requested=config['model'],base_url=config['base_url'],repeats=args.repeats,
                    thinking=config.get('thinking'),reasoning=config.get('reasoning'),provider=config.get('provider'))
        args.out.mkdir(parents=True,exist_ok=True)
        path=args.out/'plan.json'
        if path.exists() and json.loads(path.read_text())!=plan:
            raise ValueError('existing frozen plan differs; choose another output directory')
        if not path.exists():path.write_text(json.dumps(plan,indent=2))
    elif args.resume_frozen:
        plan=json.loads((args.out/'plan.json').read_text())
        config=load_config(args.config)
        if (plan['model_requested']!=config['model'] or plan['base_url']!=config['base_url'] or
                plan['repeats']!=args.repeats or plan['prompt_sha256']!=digest(PROMPT.read_text()) or
                plan['max_request_bytes']!=args.max_request_bytes or plan.get('thinking')!=config.get('thinking') or
                plan.get('reasoning')!=config.get('reasoning') or plan.get('provider')!=config.get('provider')):
            raise ValueError('frozen plan differs from current judge configuration')
    else:
        plan,config=prepare(args)
    print(f"Frozen {len(plan['records'])} outputs, {len(plan['records'])*plan['repeats']} calls, requested model {config['model']}",flush=True)
    if args.prepare_only:return
    if args.summarize_only:
        summarize(args.out,plan)
        return
    (args.out/'calls').mkdir(exist_ok=True)
    if args.revalidate:
        records={r['id']:r for r in plan['records']}
        for path in (args.out/'calls').glob('*.json'):
            result=json.loads(path.read_text())
            if result.get('value') or not result.get('raw'):continue
            files=read_frozen_files(records[result['id']])
            try:
                choice=result['raw']['choices'][0]
                if choice.get('finish_reason')!='stop':continue
                value,changes=canonicalize_evidence(parse_response(choice['message']['content']),files)
                result['value']=validate(value,files)
                result['evidence_normalizations']=changes
                result['validation_error']=None
                path.write_text(json.dumps(result,indent=2))
            except (ValueError,KeyError,TypeError):pass
        summarize(args.out,plan)
        return
    tasks=[]
    for record in plan['records']:
        for index in range(plan['repeats']):
            path=args.out/'calls'/f"{record['id']}.{index+1}.json"
            saved=json.loads(path.read_text()) if path.exists() else None
            retryable=saved is not None and not saved.get('value') and not (saved.get('error') or '').startswith('complete input exceeds preregistered byte bound')
            if saved is None or (args.retry_errors and retryable):
                tasks.append((record,index,path))
    random.Random(20260927).shuffle(tasks)
    if args.only_record_id:
        if args.only_record_id not in {record['id'] for record in plan['records']}:
            p.error('--only-record-id is absent from the frozen plan')
        tasks=[task for task in tasks if task[0]['id']==args.only_record_id]
    if args.only_record_ids_file:
        ids=set(json.loads(args.only_record_ids_file.read_text()))
        if not ids or not ids.issubset({record['id'] for record in plan['records']}):
            p.error('--only-record-ids-file must contain frozen record IDs')
        tasks=[task for task in tasks if task[0]['id'] in ids]
    if args.empty_only:
        tasks=[task for task in tasks if not read_frozen_files(task[0])['candidate.js'].strip()]
    if args.limit_calls is not None:tasks=tasks[:args.limit_calls]
    quota_stop=threading.Event()
    (args.out/'execution_status.json').write_text(json.dumps({'status':'running','scheduled_slots':len(tasks)},indent=2))
    def work(task):
        record,index,path=task
        if quota_stop.is_set():return False,'not attempted: batch stopped for member quota'
        if path.exists():
            history=args.out/'previous_attempts'
            history.mkdir(exist_ok=True)
            (history/f'{path.stem}.{time.time_ns()}.json').write_text(path.read_text())
        files=read_frozen_files(record)
        numbered={name:'\n'.join(f'{i}: {line}' for i,line in enumerate(text.splitlines(),1)) for name,text in files.items()}
        bound=len(json.dumps(numbered,ensure_ascii=False).encode())+len(PROMPT.read_bytes())
        result={'id':record['id'],'repeat':index+1,'input_bytes_bound':bound,'model_requested':config['model'],
                'temperature':0,'prompt_sha256':plan['prompt_sha256']}
        if not files['candidate.js'].strip():
            result['value']={'summary':'Empty output','dimensions':{d:{'score':1,'explanation':'Empty output','evidence':[]} for d in DIMS}}
            result['deterministic_empty']=True
        elif bound>args.max_request_bytes:
            result['error']='complete input exceeds preregistered byte bound; no truncation'
        else:
            transport_errors=[]
            for attempt in range(3):
                try:
                    result.update(invoke(config,files,args.timeout))
                    break
                except Exception as exc:
                    error=type(exc).__name__+': '+str(exc)[:120]
                    transport_errors.append(error)
                    if isinstance(exc,ProviderQuotaExceeded):quota_stop.set()
                    transient=('HTTP status 429' in error or 'URLError:' in error or
                               'RemoteDisconnected:' in error or 'ConnectionResetError:' in error or
                               'timed out' in error or any(f'HTTP status {code}' in error for code in (500,502,503,504)))
                    if transient and attempt<2:
                        time.sleep((20 if 'HTTP status 429' in error else 5)*(attempt+1))
                        continue
                    result['error']=error
                    break
            result['transport_errors']=transport_errors
        path.write_text(json.dumps(result,indent=2))
        return bool(result.get('value')),result.get('error') or result.get('validation_error')
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        futures=[pool.submit(work,t) for t in tasks]
        for i,f in enumerate(as_completed(futures),1):
            valid,error=f.result()
            print(f'[{i}/{len(tasks)}] valid={valid}'+(f' error={error}' if error else ''),flush=True)
    rows,summary=summarize(args.out,plan)
    status={'status':'blocked_member_quota' if quota_stop.is_set() else 'batch_finished',
            'planned_outputs':len(rows),'complete_outputs':sum(r['status']=='ok' for r in rows),
            'saved_slots':len(list((args.out/'calls').glob('*.json'))),
            'scheduled_slots':len(tasks),'human_validation':'not conducted'}
    if quota_stop.is_set():status['provider_error_code']='MEMBER_QUOTA_EXCEEDED'
    (args.out/'execution_status.json').write_text(json.dumps(status,indent=2))
    print(f"Complete {plan['repeats']}-call outputs: {sum(r['status']=='ok' for r in rows)}/{len(rows)}",flush=True)

if __name__=='__main__':main()
