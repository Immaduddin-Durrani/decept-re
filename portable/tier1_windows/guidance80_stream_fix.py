"""Normalize truncated HTTP chunks into the existing accounted SSE retry path."""
from http.client import IncompleteRead

def normalize_reader(reader):
    def read(*args,**kwargs):
        try:return reader(*args,**kwargs)
        except IncompleteRead:
            # The original reader retains parsed partial chunks in its finally.
            # Never use incomplete content as an action or invent token usage.
            raise ValueError('Incomplete SSE response') from None
    return read

def install():
    from . import retry_client
    previous=retry_client.audited_read_stream
    def audited(response,**kwargs):
        reader=kwargs.pop('reader',None) or retry_client.read_stream
        return previous(response,reader=normalize_reader(reader),**kwargs)
    retry_client.audited_read_stream=audited
