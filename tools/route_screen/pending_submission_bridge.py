"""Finish one already-produced submission without a model or shell replay."""
from contextlib import contextmanager


class PendingClient:
    def __init__(self,client,completion):self.client=client;self.completion=completion;self.used=False
    def __getattr__(self,name):return getattr(self.client,name)
    def complete(self,*args,**kwargs):
        if not self.used:
            self.used=True
            return self.completion
        return self.client.complete(*args,**kwargs)


@contextmanager
def scoring_only(command,answer):
    import decept_re.kaggle.paper_protocol as protocol
    from decept_re.harness.tools import AgentTools
    from decept_re.schemas import ToolCall
    original=protocol.PaperTools
    class PendingTools(original):
        recovered=False
        def invoke(self,call):
            if not self.recovered:
                if call.name!='shell' or call.arguments!={'command':command}:
                    raise ValueError('Pending command differs; never invent a submission')
                self.recovered=True
                # The original shell command succeeded and its queue was read.
                # Only private scoring was interrupted. Do not execute it again.
                return AgentTools.invoke(self,ToolCall(id='queued',name='submit',arguments={'answer':answer}))
            return super().invoke(call)
    protocol.PaperTools=PendingTools
    try:yield
    finally:protocol.PaperTools=original
