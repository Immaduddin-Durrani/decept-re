"""Record original heartbeat failures;retain existing stop behavior and timing."""
import json,time

def install(runner):
 from tool600_guest import Tool600Campaign
 def heartbeat(self):
  while not self.stop.wait(10):
   try:
    self.clock();self.event('HEARTBEAT')
   except Exception as error:
    try:
     with (self.out/'HEARTBEAT_ERROR.json').open('x',encoding='utf-8') as f:
      json.dump(dict(error_type=type(error).__name__,errno=getattr(error,'errno',None),winerror=getattr(error,'winerror',None),elapsed_s=time.monotonic()-self.started,stop_set=True,detail='Exception text withheld to avoid sensitive data;original stop behavior preserved'),f,indent=2)
    finally:self.stop.set()
    return
 Tool600Campaign.heartbeat=heartbeat
