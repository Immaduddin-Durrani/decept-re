"""Per-request HTTP timing only. Never records credentials, payloads or exception text."""
import http.client
import time
import urllib.request
from mistral_progress900_transport import URL,NoRedirect


def open_request(request, *, timeout):
    if request.full_url!=URL:raise ValueError('Unexpected inference destination')
    save=getattr(request,'_transport_trace_save',lambda value:None)
    stamp=time.monotonic();stages=[]
    def mark(stage,status,**fields):
        stages.append(dict(stage=stage,status=status,seconds=round(time.monotonic()-stamp,3),**fields))
    class Connection(http.client.HTTPSConnection):
        def connect(self):
            mark('connect_dns_tcp_tls','started')
            try:super().connect()
            except BaseException as error:
                mark('connect_dns_tcp_tls','failed',error_type=type(error).__name__);raise
            mark('connect_dns_tcp_tls','finished')
        def send(self,data):
            if self.sock is None:self.connect()
            mark('upload','started')
            try:super().send(data)
            except BaseException as error:
                mark('upload','failed',error_type=type(error).__name__);raise
            mark('upload','finished')
        def getresponse(self):
            mark('wait_response_headers','started')
            try:response=super().getresponse()
            except BaseException as error:
                mark('wait_response_headers','failed',error_type=type(error).__name__);raise
            mark('wait_response_headers','finished',http_status=response.status)
            return response
    class Handler(urllib.request.HTTPSHandler):
        def https_open(self,req):
            return self.do_open(Connection,req,context=self._context)
    try:
        return urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect(),Handler()).open(request,timeout=timeout)
    finally:
        save(dict(version='http-stage-timing-v1',effective_socket_timeout_s=timeout,stages=stages,
                  duration_s=round(time.monotonic()-stamp,3),
                  connection_note='DNS/TCP/TLS are grouped; header wait includes server or network delay. No server-side cause inferred.'))
