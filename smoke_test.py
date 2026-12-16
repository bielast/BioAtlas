"""Check the MCP wire protocol and optionally run one local image through all models."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
EXPECTED = {'rank_image','identify','lookup','gallery','museums','databases','fulltext','matrix'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--vision', action='store_true')
    args = parser.parse_args()
    calls = [('initialize', {'protocolVersion':'2025-06-18', 'capabilities':{},
                             'clientInfo':{'name':'bioatlas-smoke','version':'1'}}),
             ('tools/list', {})]
    if args.vision:
        image = next((ROOT/'USNM').glob('*.jpg'))
        calls.append(('tools/call', {'name':'rank_image', 'arguments':{'image_path':str(image),'limit':5}}))
    data = ''.join(json.dumps(dict(jsonrpc='2.0',id=i,method=m,params=p))+'\n'
                   for i,(m,p) in enumerate(calls,1))
    result = subprocess.run([sys.executable,'-B','-X','utf8',str(ROOT/'server.py')],
                            input=data, capture_output=True, encoding='utf8',check=True, timeout=300)
    answers = [json.loads(line)['result'] for line in result.stdout.splitlines()]
    assert len(answers)==len(calls), result.stderr[:500]
    assert answers[0]['serverInfo']['version']==(ROOT/'VERSION').read_text().strip()
    assert {tool['name'] for tool in answers[1]['tools']}==EXPECTED
    print(answers[0]['serverInfo'],len(EXPECTED),'tools OK')
    if args.vision:
        assert not answers[2].get('isError'), answers[2]['content'][0]['text']
        r=json.loads(answers[2]['content'][0]['text'])
        assert not r['issues'] and len(r['ranked'])==5 and len(r['leads'])==2 and r['inat'] and r['neighbors'],r['issues']
        print('Offline vision OK')


if __name__=='__main__':
    main()
