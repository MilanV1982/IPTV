import re, gzip, urllib.request, xml.etree.ElementTree as E, unicodedata, datetime
from pathlib import Path
P=Path(__file__).resolve().parent

def norm(s):
    s=unicodedata.normalize('NFKD',s.lower())
    return re.sub('[^a-z0-9]','',re.sub(r'\s*\(.*?\)','',s))

def get(url):
    with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0'}),timeout=45) as r: data=r.read()
    return gzip.decompress(data) if data.startswith(b'\x1f\x8b') else data

def ensure_n1_logo():
    path=P/'logos'/'n1.png'
    if path.exists() and path.read_bytes().startswith(b'\x89PNG\r\n\x1a\n'): return
    data=get('https://www.lyngsat.com/logo/tv/nn/n1_rs.png')
    if not data.startswith(b'\x89PNG\r\n\x1a\n'): raise ValueError('N1 source is not PNG')
    path.parent.mkdir(exist_ok=True)
    path.write_bytes(data)

def main():
    try: ensure_n1_logo()
    except Exception as e: print('N1 logo download failed:',e)

    targets={}; lines=(P/'IPTV_Combined_Final.m3u.m3u').read_text().splitlines()
    aliases={'N1 Srbija':['N1 Serbia','N1 Srbija','N1 RS','N1'], 'RTV 1':['RTV 1','RTV1','RTV 1 Vojvodina','RTV 1 HD'], 'RTV 2':['RTV 2','RTV2','RTV 2 Vojvodina','RTV 2 HD']}
    for i,line in enumerate(lines):
        if not line.startswith('#EXTINF') or 'radio="true"' in line: continue
        name=line.split(',',1)[1]; cid=re.search(r'tvg-id="([^"]+)"',line)[1]
        targets[cid]=(name,{norm(x) for x in aliases.get(name,[name])},re.search(r'plu-([a-f0-9]+)',lines[i+1]))
    root=E.Element('tv'); covered=set(); programmes=[]
    urls=['https://epgshare01.online/epgshare01/epg_ripper_RS1.xml.gz','https://www.open-epg.com/files/serbia1.xml.gz','https://i.mjh.nz/PlutoTV/all.xml.gz']
    urls += ['https://epgshare01.online/epgshare01/epg_ripper_'+x+'.xml.gz' for x in ['US2','US1','UK1','DE1','CA2','AU1','SAMSUNG1','RAKUTEN1']]
    now=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d%H%M%S')
    for url in urls:
        try:
            src=E.fromstring(get(url)); by={}
            for item in src.findall('programme'):
                if item.get('stop','')[:14] >= now: by.setdefault(item.get('channel'),[]).append(item)
            for cid,(name,names,pluto) in targets.items():
                if cid in covered: continue
                if cid.startswith('local.') and not ('RS1' in url or 'serbia' in url): continue
                for ch in src.findall('channel'):
                    sid=ch.get('id','')
                    if not by.get(sid): continue
                    if pluto and 'PlutoTV' in url: match=pluto[1] in sid
                    else: match=sid==cid or any(norm(n.text or '') in names for n in ch.findall('display-name'))
                    if not match: continue
                    ch.set('id',cid); root.append(ch)
                    for item in by[sid]: item.set('channel',cid); programmes.append(item)
                    covered.add(cid); break
        except Exception as e: print(url,e)
    report='Covered: '+', '.join(sorted(covered))+'\nMissing: '+', '.join(sorted(set(targets)-covered))+'\n'
    (P/'epg-report.txt').write_text(report); print(report)
    if not programmes: raise SystemExit('No current programmes; existing EPG preserved')
    # Preserve playlist icons, including channels without schedule data.
    channels={ch.get('id'):ch for ch in root.findall('channel')}
    for line in lines:
        if not line.startswith('#EXTINF'): continue
        ident=re.search(r'tvg-id="([^"]+)"',line)
        logo=re.search(r'tvg-logo="([^"]+)"',line)
        if not ident or not logo: continue
        cid=ident[1]; ch=channels.get(cid)
        if ch is None:
            ch=E.SubElement(root,'channel',id=cid)
            E.SubElement(ch,'display-name').text=line.split(',',1)[1]
            channels[cid]=ch
        for icon in ch.findall('icon'): ch.remove(icon)
        E.SubElement(ch,'icon',src=logo[1])
    root.extend(programmes); E.ElementTree(root).write(P/'epg.xml',encoding='utf-8',xml_declaration=True)
if __name__=='__main__': main()
