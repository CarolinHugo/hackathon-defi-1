import json
from pathlib import Path
import httpx
from app.vision import propose_traces


def test_vision_reads_dimensions_without_delegating_point_coordinates(monkeypatch):
    payloads=[]
    class LocalClient:
        def __init__(self,**kwargs):pass
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def post(self,url,**kwargs):
            payloads.append(kwargs['json'])
            return httpx.Response(200,json={'response':json.dumps({'visible_dimensions':[]})},request=httpx.Request('POST',url))
    monkeypatch.setattr('app.vision.httpx.Client',LocalClient)
    result=propose_traces(Path(__file__).parent/'fixtures/chair-clean.png')
    assert result['supported'] and len(result['traces']['hole_outline'])>=6
    assert result['visible_dimensions']==[]
    assert 'traces' not in payloads[0]['format']['properties']
