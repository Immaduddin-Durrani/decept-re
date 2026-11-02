import http.client
from types import SimpleNamespace
import urllib.request
import pytest
from portable.tier1_windows import transport_trace as trace

@pytest.mark.parametrize('fail',[False,True])
def test_stages_and_secret_free_record(monkeypatch,fail):
    saved=[]
    monkeypatch.setattr(http.client.HTTPSConnection,'connect',lambda self:setattr(self,'sock',object()))
    monkeypatch.setattr(http.client.HTTPSConnection,'send',lambda self,data:None)
    def response(self):
        if fail:raise TimeoutError('secret-value-must-not-be-saved')
        return SimpleNamespace(status=200)
    monkeypatch.setattr(http.client.HTTPSConnection,'getresponse',response)
    def build(*handlers):
        h=handlers[-1]
        def opened(req,timeout):
            def do_open(cls,req,**kw):
                c=cls('integrate.api.nvidia.com',timeout=timeout)
                c.send(b'secret-payload');return c.getresponse()
            h.do_open=do_open
            return h.https_open(req)
        return SimpleNamespace(open=opened)
    monkeypatch.setattr(urllib.request,'build_opener',build)
    req=urllib.request.Request(trace.URL,data=b'secret-payload',headers={'Authorization':'secret-key'})
    req._transport_trace_save=saved.append
    if fail:
        with pytest.raises(TimeoutError):trace.open_request(req,timeout=180)
    else:assert trace.open_request(req,timeout=180).status==200
    assert saved[0]['effective_socket_timeout_s']==180
    assert [x['stage'] for x in saved[0]['stages']]==['connect_dns_tcp_tls']*2+['upload']*2+['wait_response_headers']*2
    assert saved[0]['stages'][-1]['status']==('failed' if fail else 'finished')
    assert 'secret' not in str(saved)
