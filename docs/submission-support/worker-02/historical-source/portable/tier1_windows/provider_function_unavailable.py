"""Exact structured NIM404 deployment fault;never classifies all404s alike."""
import re

_UUID=r'[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}'
_DETAIL=re.compile(r"Function id '"+_UUID+r"' version '(?:null|"+_UUID+r")': Specified function in account '[^'\r\n]{1,256}' is not found")


def is_provider_function_unavailable(failure):
    if not isinstance(failure,dict) or type(failure.get('http_status')) is not int or failure['http_status']!=404:return False
    v=failure.get('validation');detail=v.get('detail') if isinstance(v,dict) else None
    return isinstance(detail,str) and _DETAIL.fullmatch(detail) is not None


def sanitize_validation(value):
    # Account routing identifiers are useful for support but are not public evidence.
    return {k:re.sub(r"account '[^']*'","account '[REDACTED_ACCOUNT]'",v) if isinstance(v,str) else v for k,v in value.items()}
