"""End-to-end STG integration checks; does not solve tasks or invoke a model judge."""
from pathlib import Path
import argparse
import hashlib
import json
import re
import sqlite3
import time
import urllib.error
import urllib.request

ROOT = Path('/srv/stg')
APPS = ['quickbooks','taxjar','excel','whatsapp','zoom','word','acrobat','outlook']
PORTS = {s: 7201 + i for i,s in enumerate(APPS)} | {'filesystem': 7210, 'tp27_evidence': 7211}
SESSIONS = {}

def rpc(app, payload):
    headers = {'Content-Type':'application/json','Accept':'application/json, text/event-stream'}
    session, protocol = SESSIONS.get(app, (None,None))
    if session:
        headers['Mcp-Session-Id'] = session
    if protocol:
        headers['MCP-Protocol-Version'] = protocol
    request = urllib.request.Request(f'http://127.0.0.1:{PORTS[app]}/mcp', data=json.dumps(payload).encode(), headers=headers)
    with urllib.request.urlopen(request, timeout=300) as response:
        raw = response.read().decode()
        session = response.headers.get('Mcp-Session-Id') or session
        if not raw:
            return {}
        if response.headers.get('Content-Type','').startswith('text/event-stream'):
            raw = '\n'.join(line[6:] for line in raw.splitlines() if line.startswith('data: '))
        result = json.loads(raw)
        if payload.get('method') == 'initialize':
            protocol = result['result']['protocolVersion']
        SESSIONS[app] = session, protocol
        assert 'error' not in result, (app,result)
        return result

def call(app, name, arguments):
    result = rpc(app, {'jsonrpc':'2.0','id':3,'method':'tools/call', 'params':{'name':name,'arguments':arguments}})['result']
    assert not result.get('isError'), (app,name,result)
    assert result.get('content'), (app,name,'empty content')
    for block in result['content']:
        if block.get('type') != 'text':
            continue
        text = block.get('text','')
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError:
            assert not re.match(r'(?i)^\s*(error|failed)\b',text), (app,name,text[:200])
            continue
        if isinstance(parsed,dict):
            assert not parsed.get('error') and parsed.get('status') != 'error' and parsed.get('success') is not False and parsed.get('ok') is not False, (app,name,parsed)
    return result

def decoded(result):
    if result.get('structuredContent') is not None:
        data = result['structuredContent']
        return data.get('result', data) if isinstance(data,dict) else data
    blocks = [c['text'] for c in result['content'] if c.get('type')=='text']
    if len(blocks) == 1:
        try:
            return json.loads(blocks[0])
        except json.JSONDecodeError:
            return blocks[0]
    return blocks

def main():
    report = {'servers': [], 'source_task_read_checks': [], 'new_model_rollouts': 0}
    catalogs = {}
    for app in PORTS:
        for attempt in range(80):
            try:
                rpc(app, {'jsonrpc':'2.0','id':1,'method':'initialize','params':{'protocolVersion':'2025-03-26','capabilities':{},'clientInfo':{'name':'stg-integration-validation','version':'1'}}})
                break
            except (OSError,urllib.error.HTTPError):
                time.sleep(0.5)
        else:
            raise RuntimeError('MCP readiness failed: '+app)
        rpc(app, {'jsonrpc':'2.0','method':'notifications/initialized'})
        tools = rpc(app, {'jsonrpc':'2.0','id':2,'method':'tools/list','params':{}})['result']['tools']
        assert tools and len({t['name'] for t in tools}) == len(tools)
        catalogs[app] = tools
        entry = {'name':app,'tools':len(tools),'tool_names':[t['name'] for t in tools], 'initialize_and_discovery':'passed'}
        if app in APPS:
            safe = [t for t in tools if not t.get('inputSchema',{}).get('required') and re.search(r'(^|_)(list|read|search|find)_',t['name'])]
            assert safe, app
            call(app,safe[0]['name'],{})
            entry['representative_read'] = safe[0]['name']
        report['servers'].append(entry)
        print('MCP_CATALOG_AND_READ_OK',app,len(tools),flush=True)
    report['original_app_tool_count'] = sum(len(catalogs[a]) for a in APPS)
    for case in json.loads((ROOT/'task_probe_cases.json').read_text()):
        known = next(t for t in catalogs[case['app']] if t['name']==case['tool'])
        allowed = set(known['inputSchema'].get('properties',{}))
        arguments = {k:v for k,v in case['arguments'].items() if k in allowed}
        result = call(case['app'],case['tool'],arguments)
        report['source_task_read_checks'].append({**case, 'passed':True,
            'response_sha256':hashlib.sha256(json.dumps(result,sort_keys=True).encode()).hexdigest()})
        print('SOURCE_TASK_READ_OK',case['display_id'],case['app'],case['tool'],flush=True)
    assert len(report['source_task_read_checks']) == 30
    code = '''from pathlib import Path
from docx import Document
from openpyxl import Workbook
output=Path('output');output.mkdir(exist_ok=True)
d=Document();d.add_paragraph('STG integration fixture');d.save(output/'STG_fixture.docx')
w=Workbook();s=w.active;s.title='Checks';s['A1']=2;s['A2']=3;s['A3']='=SUM(A1:A2)';w.save(output/'STG_fixture.xlsx')
try:
    open('/srv/stg/state/outlook/data.db','rb').read(1)
    raise RuntimeError('Workspace child can read private app state')
except PermissionError:
    print('PRIVATE_APP_STATE_DENIED')
print('DOCX_XLSX_CREATED')
'''
    value = decoded(call('filesystem','run_python',{'code':code,'timeout_seconds':120}))
    assert value['exit_code']==0 and 'DOCX_XLSX_CREATED' in value['stdout'] and 'PRIVATE_APP_STATE_DENIED' in value['stdout'],value
    report['workspace_file_authoring_and_private_state_boundary'] = 'passed'
    docx = decoded(call('tp27_evidence','inspect_deliverable',{'filename':'output/STG_fixture.docx'}))
    xlsx = decoded(call('tp27_evidence','inspect_deliverable',{'filename':'output/STG_fixture.xlsx'}))
    assert 'STG integration fixture' in str(docx)
    assert 'SUM(A1:A2)' in str(xlsx) and 'Checks' in str(xlsx)
    report['original_docx_xlsx_parser_and_formula_roundtrip'] = 'passed'
    title = 'STG synthetic lifecycle validation document'
    with sqlite3.connect(ROOT/'state/word/data.db') as c:
        existing = c.execute('SELECT count(*) FROM documents WHERE title=?',(title,)).fetchone()[0]
    if existing == 0:
        call('word','create_new_document',{'title':title})
    with sqlite3.connect(ROOT/'state/word/data.db') as c:
        assert c.execute('SELECT count(*) FROM documents WHERE title=?',(title,)).fetchone()[0]==1
    final = decoded(call('tp27_evidence','query_database',{'app':'word','version':'final',
        'sql':"SELECT count(*) AS n FROM documents WHERE title='"+title+"'"}))
    initial = decoded(call('tp27_evidence','query_database',{'app':'word','version':'initial',
        'sql':"SELECT count(*) AS n FROM documents WHERE title='"+title+"'"}))
    assert final['rows']==[[1]] and initial['rows']==[[0]], (final,initial)
    report['mcp_write_and_initial_final_evidence_separation'] = 'passed'
    source_index = decoded(call('tp27_evidence','query_database',{'app':'evidence_index',
        'sql':'SELECT id FROM records WHERE id IN (7405924,7406126) ORDER BY id'}))
    assert source_index['rows']==[[7405924],[7406126]],source_index
    report['original_source_evidence_index_record_ids'] = 'passed'
    (ROOT/'runtime_probe_core_validation.json').write_text(json.dumps(report,indent=2)+'\n')
    for app in APPS:
        for endpoint in ['/api/sql','/api/state','/api/v2/state','/api/schema']:
            request=urllib.request.Request(f'http://127.0.0.1:{5001+APPS.index(app)}'+endpoint,
                data=b'{"sql":"SELECT 1"}' if endpoint.endswith('sql') else None,headers={'Content-Type':'application/json'})
            try:
                with urllib.request.urlopen(request,timeout=10) as r:
                    raise AssertionError((app,endpoint,'privileged endpoint is unauthenticated'))
            except urllib.error.HTTPError as e:
                assert e.code in [401,403], (app,endpoint,e.code)
    report['privileged_api_authentication'] = 'passed'
    report['passed'] = True
    (ROOT/'runtime_probe_validation.json').write_text(json.dumps(report,indent=2)+'\n')
    print('RUNTIME_PROBE_COMPLETE',report['original_app_tool_count'],flush=True)

if __name__=='__main__':
    main()
