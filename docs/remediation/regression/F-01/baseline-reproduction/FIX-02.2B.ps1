#requires -Version 5.1
# F-01 reproduction. Transaction rollback only.
& {
    Set-StrictMode -Version Latest
    $ErrorActionPreference = 'Stop'
    $repo = 'C:\Data\Downloads\Documents\Downloads\Python\Programme\Cost_per_Token_Meter'
    $root = Join-Path $env:LOCALAPPDATA 'CTM-Regression'
    $python = Join-Path $root 'venv\Scripts\python.exe'
    $expected = '3563ab8e44b8a26b06a906cdbf80748ce6fa68d9'
    function Confirm-RegressionTree {
        $head = git -C $repo rev-parse HEAD
        if ($LASTEXITCODE -ne 0 -or $head -ne $expected) { throw 'Unexpected HEAD.' }
        $status = @(git -C $repo status --porcelain --untracked-files=all)
        if ($LASTEXITCODE -ne 0 -or $status.Count) { throw 'Repository not clean.' }
    }
    Write-Host '=== FIX-02.2B | F-01 BASELINE REPRODUCTION ==='
    Confirm-RegressionTree
    if ($env:CTM_DATABASE_URL -or $env:CTM_TEST_DATABASE_URL -or $env:DOCKER_HOST) {
        throw 'Endpoint override present.'
    }
    $cid = docker --context desktop-linux inspect --type container --format '{{.Id}}' ctm-regression-pg
    if ($LASTEXITCODE -ne 0 -or $cid -notmatch '^[0-9a-f]{64}$') { throw 'Test container unavailable.' }
    $binding = @(docker --context desktop-linux port $cid 5432/tcp)
    if ($LASTEXITCODE -ne 0 -or $binding.Count -ne 1 -or $binding[0] -ne '127.0.0.1:55432') { throw 'Port mismatch.' }
    $stamp = docker --context desktop-linux exec $cid psql -X -w -At -U ctm_regression_runner -d ctm_regression -c 'SELECT extract(epoch from pg_postmaster_start_time())::text'
    if ($LASTEXITCODE -ne 0 -or $stamp -notmatch '^[0-9]+[.][0-9]+$') { throw 'Cannot identify test server.' }
    $cred = Import-Clixml -LiteralPath (Join-Path $root 'FIX-01.2B\ctm_regression_runner.xml')
    if ($cred.UserName -cne 'ctm_regression_runner') { throw 'Unexpected credential.' }
    $selfHash = (Get-FileHash -LiteralPath $PSCommandPath -Algorithm SHA256).Hash
    $code = @'
import sys, os, re, json, uuid, datetime as dt, hashlib, traceback, contextlib, logging
from pathlib import Path
from decimal import Decimal as D
import psycopg
from psycopg import sql
from psycopg.rows import dict_row

def check(ok, label):
    if not ok:
        raise RuntimeError(label)

def oracle(g,r):
    ledger = {k:50 for k in 'ABCD'}
    unique = sorted(set(g).union(r))
    qty = sum(ledger[k] for k in unique)
    return dict(events=unique,requests=len(unique),tokens=qty,usd=D(qty)*D(1000)/D(1000000))

stamp, base, directory, digest = sys.argv[1:]
pw = sys.stdin.readline().strip()
check(sys.prefix != sys.base_prefix and re.fullmatch('[A-F0-9]{64}',pw),'environment')
for k in list(os.environ):
    if k.startswith(('PG','CTM_')):
        del os.environ[k]
os.environ['CTM_DATABASE_URL']='postgresql://ctm_regression_runner:'+pw+'@127.0.0.1:55432/ctm_regression'
logging.disable(logging.CRITICAL)
root=Path.cwd()
sys.path.insert(0,str(root/'src'))
files=sorted((root/'db/migrations').glob('*.sql'))
check([p.name for p in files]==['0001_schema_v1_3.sql','0002_application.sql'],'migration set')
scripts={p.name:p.read_text(encoding='utf-8') for p in files}
run=uuid.uuid4().hex
path=Path(directory)/('F01-'+run+'.jsonl')
start=dt.datetime(2026,12,1,10,tzinfo=dt.timezone.utc)
end=start+dt.timedelta(hours=1)
stage='initialization'

def verify(cur):
    cur.execute('''SELECT current_database() AS db,current_user AS usr,
        extract(epoch from pg_postmaster_start_time())::text AS started,
        current_setting('server_version_num')::int AS version,
        current_setting('row_security') AS rls,
        rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls AS elevated,
        has_database_privilege(current_database(),'CREATE') AS allowed
        FROM pg_roles WHERE rolname=current_user''')
    row=cur.fetchone()
    check(row and row['db']=='ctm_regression' and row['usr']=='ctm_regression_runner'
          and row['started']==stamp and row['version']//10000==16 and row['rls']=='on'
          and not row['elevated'] and row['allowed'],'target')
    cur.execute('''SELECT nspname FROM pg_namespace WHERE nspname !~ '^pg_' AND nspname <> 'information_schema' ''')
    check(cur.fetchall()==[dict(nspname='public')],'schemas')
    cur.execute('''SELECT count(*) AS n FROM pg_tables WHERE schemaname='public' ''')
    check(cur.fetchone()['n']==0,'public')
    return row['version']

def exercise(cur, schema, r, order, record):
    global stage
    stage='schema'
    cur.execute(sql.SQL('CREATE SCHEMA {}').format(sql.Identifier(schema)))
    cur.execute(sql.SQL('SET LOCAL search_path TO {}').format(sql.Identifier(schema)))
    cur.execute('''SELECT current_schema() AS s, set_config('ctm.role','system',true),
        set_config('ctm.actor','f01-baseline',true),set_config('ctm.tenant_id','',true)''')
    check(cur.fetchone()['s']==schema,'search path')
    for stage,script in scripts.items():
        cur.execute(script)
    stage='catalog'
    seed.seed_catalog(cur)
    cur.execute('''INSERT INTO tenant(tenant_id,name) VALUES ('f01','F01');
        INSERT INTO app(app_id,tenant_id,name) VALUES ('tool','f01','Tool');
        INSERT INTO api_key(api_key_id,app_id,created) VALUES ('ref','tool','2026-01-01');
        INSERT INTO deployment(deployment_id,model_name,valid_from) VALUES ('dep','Model','2026-01-01');
        INSERT INTO token_weight(deployment_id,valid_from,w_output) VALUES ('dep','2026-01-01',1);
        INSERT INTO tenant_contract(tenant_id,valid_from,tariff) VALUES ('f01','2026-01-01','token');
        INSERT INTO rate_card(rate_card_id,deployment_id,token_class,price_per_million,valid_from)
        VALUES ('standard','dep','output',1000,'2026-01-01')''')
    class Context:
        principal_id='f01-baseline'
        def tx(self):
            return contextlib.nullcontext(cur)
    principal=Context()
    scope=dict(tenant_id='f01',app_id='tool',deployment_id='dep',api_key_id='ref',route_tier='T1')
    gw=dict(scope,ts_start=start.isoformat(),ts_end=end.isoformat(),output=100,requests=2,source='gateway')
    req=[dict(scope,request_id=k,ts=(start+dt.timedelta(minutes=5+10*'ABCD'.index(k))).isoformat(),
              output_tokens=50,status='ok') for k in r]
    for feed in order:
        stage='ingest-'+feed
        if feed=='G':
            check(api.ingest_usage(body=dict(records=[gw]),p=principal)['accepted']==1,'G')
        else:
            check(api.ingest_requests(body=dict(requests=req),p=principal)['accepted']==2,'R')
    stage='rollup'
    rollup.rollup_requests(cur,start,end)
    cur.execute('SELECT request_id,ts,status,output_tokens FROM request_usage ORDER BY request_id')
    record['requests']=cur.fetchall()
    check([(v['request_id'],v['output_tokens'],v['status']) for v in record['requests']]==[(k,50,'ok') for k in r],'request evidence')
    cur.execute('SELECT * FROM usage_interval ORDER BY source')
    raw=record['intervals']=cur.fetchall()
    check([x['source'] for x in raw]==['gateway','request_rollup'] and all(
        x['output_tokens']==100 and x['requests']==2 and x['failed_requests']==0 and
        x['ts_start']==start and x['ts_end']==end and all(x[k]==v for k,v in scope.items())
        for x in raw),'interval evidence')
    stage='allocation'
    record['allocation']=allocation.allocate(cur,start,end,actor='f01-baseline')
    stage='draft'
    inv=billing.generate(cur,'f01',start.date(),end.date()+dt.timedelta(days=1))
    check(inv['tariff']=='token','tariff')
    stage='finalize'
    billing.finalize(cur,inv['invoice_id'])
    cur.execute('SELECT status, total, currency, finalized_at FROM invoice WHERE invoice_id=%s',(inv['invoice_id'],))
    record['invoice_id']=inv['invoice_id']
    h=record['header']=cur.fetchone()
    cur.execute('SELECT line_type,token_class,quantity,unit_price_per_million,amount FROM invoice_line WHERE invoice_id=%s ORDER BY line_no',(inv['invoice_id'],))
    lines=record['lines']=cur.fetchall()
    total=record['line_sum']=sum(x['amount'] for x in lines)
    check(h['status']=='final' and h['finalized_at'] and h['currency']=='USD' and total==h['total']
          and len(lines)==1 and lines[0]['token_class']=='output' and lines[0]['line_type']=='usage'
          and lines[0]['unit_price_per_million']==1000,'invoice evidence')
    q=lines[0]['quantity']
    ref=record['expected']
    record.update(tokens=q,usd=total,delta=total-ref['usd'],
                  verdict='PASS' if q==ref['tokens'] and total==ref['usd'] else 'FAIL',
                  historical_match=q==200 and total==D('0.20'))

def emit(obj):
    report.write(json.dumps(obj,default=str,sort_keys=True)+'\n')
    report.flush()

with path.open('x',encoding='utf-8') as report:
    print('Evidence:',path,flush=True)
    emit(dict(run=run,commit=base,script_sha256=digest,utc=dt.datetime.now(dt.timezone.utc),
              migrations={k:hashlib.sha256(v.encode()).hexdigest() for k,v in scripts.items()},
              mode='direct handlers, system context, uncommitted SQL, rollback per case'))
    results=[]
    try:
        stage='imports'
        from ctm import seed
        from ctm.api import main as api
        from ctm.engine import billing,rollup,allocation
        for index,r in enumerate(('AB','BC','CD'),1):
            for suffix,order in [('A','GR'),('B','RG')]:
                case=f'F01-B0{index}-{suffix}'
                schema='ctm_f01_'+uuid.uuid4().hex
                entry=dict(case=case,schema=schema,gateway='AB',request_ids=r,order=order,expected=oracle('AB',r))
                stage='connection'
                with psycopg.connect(os.environ['CTM_DATABASE_URL'],connect_timeout=5,autocommit=True,
                     options='-c timezone=UTC -c lock_timeout=5000 -c statement_timeout=30000',row_factory=dict_row) as conn:
                    with conn.cursor() as cur:
                        stage='preflight'
                        entry['version']=verify(cur)
                        try:
                            with conn.transaction(force_rollback=True):
                                exercise(cur,schema,r,order,entry)
                        finally:
                            prior=stage
                            stage='rollback-check'
                            verify(cur)
                            cur.execute('SELECT to_regnamespace(%s) IS NULL AS gone',(schema,))
                            check(cur.fetchone()['gone'],'rollback')
                            entry['rollback_verified']=True
                            stage=prior
                emit(entry)
                results.append(entry)
                print(case,order,'expected',format(entry['expected']['usd'],'.2f'),'actual',entry['usd'],
                      'tokens',entry['tokens'],entry['verdict'],'rollback PASS',flush=True)
    except Exception as exc:
        detail=dict(stage=stage,error=type(exc).__name__,sqlstate=getattr(exc,'sqlstate',None),
                    case=globals().get('case','setup'),frames=[(Path(x.filename).name,x.lineno) for x in traceback.extract_tb(exc.__traceback__)[-5:]])
        emit(detail)
        print('INCOMPLETE',detail)
        sys.exit(2)
    passed=sum(x['verdict']=='PASS' for x in results)
    match=len(results)==6 and passed==2 and all(x['historical_match'] for x in results)
    emit(dict(completed=len(results),passed=passed,failed=len(results)-passed,reproduced=match))
    print('PASS',passed,'FAIL',len(results)-passed,'Historical pattern reproduced:',match)
    sys.exit(0 if match else 3)
'@
    Push-Location -LiteralPath $repo
    try {
        $cred.GetNetworkCredential().Password | & $python -I -B -c $code $stamp $expected $root $selfHash
        $result = $LASTEXITCODE
    } finally {
        Pop-Location
        Confirm-RegressionTree
        Write-Host 'Repository clean'
    }
    if ($result -eq 3) { throw 'Completed with a different pattern. Review evidence.' }
    if ($result -ne 0) { throw 'Incomplete reproduction. Stop here.' }
    Write-Host '=== FIX-02.2B | BASELINE DEFECT REPRODUCED ==='
}
