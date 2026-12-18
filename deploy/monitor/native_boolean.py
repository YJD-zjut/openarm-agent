"""Normalize native XML booleans only where the offered schema declares boolean."""
import re

def normalize(text,tools):
    fn=re.search(r'<function=(\w+)>',text)
    if not fn:return text
    schemas={t['function']['name']:t['function'].get('parameters',{}) for t in tools}
    props=schemas.get(fn[1],{}).get('properties',{})
    def replace(match):
        key,value=match[1],match[2]
        if props.get(key,{}).get('type')=='boolean' and value.strip() in ('True','False'):
            return '<parameter='+key+'>'+value.strip().lower()+'</parameter>'
        return match[0]
    return re.sub(r'<parameter=(\w+)>(.*?)</parameter>',replace,text,flags=re.S)
