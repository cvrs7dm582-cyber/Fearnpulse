import json,re,datetime,urllib.request,html as htmlmod
from pathlib import Path
ROOT=Path(__file__).resolve().parent
def load(n):
 p=ROOT/n
 return json.loads(p.read_text(encoding='utf8')) if p.exists() else []
def save(n,rows):
 (ROOT/n).write_text(json.dumps(sorted(rows,key=lambda r:r['date']),ensure_ascii=False,indent=2)+'\n',encoding='utf8')
def merge(old,new):
 d={r['date']:r for r in old};d.update({r['date']:r for r in new});return list(d.values())
def stocks():
 from zoneinfo import ZoneInfo
 url='https://query1.finance.yahoo.com/v8/finance/chart/FRO.OL?range=1y&interval=1d'
 req=urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0'})
 with urllib.request.urlopen(req,timeout=25) as r: payload=json.load(r)
 item=payload['chart']['result'][0]
 if item['meta'].get('currency')!='NOK':raise ValueError('Wrong currency')
 return [{'date':datetime.datetime.fromtimestamp(ts,ZoneInfo('Europe/Oslo')).date().isoformat(),'close':round(float(v),2)} for ts,v in zip(item['timestamp'],item['indicators']['quote'][0]['close']) if v is not None and v>0]
def rates_from_existing():
 p=ROOT/'Frontline_indikator.html'
 if not p.exists():return []
 text=re.sub(r'\s+',' ',htmlmod.unescape(re.sub(r'<[^>]+>',' ',p.read_text(encoding='utf8'))))
 m=re.search(r'(?:Report|Rapport)\s*:?\s*(?:Uke|Week)\s*\d+\s*[-–]\s*([A-Za-z]+)\s+(\d{1,2}),?\s+(20\d\d)',text,re.I)
 if not m:return []
 date=datetime.datetime.strptime(' '.join(m.groups()),'%B %d %Y').date().isoformat();vals={}
 for name in ('VLCC','Suezmax','Aframax'):
  x=re.search(r'\b'+name+r'\s+'+name+r'\s+Modern\s+([\d\s,]+?)\s+[+−-]?\s*[\d\s,]+\s+uke\b',text,re.I)
  if not x:return []
  vals[name.lower()]=int(re.sub(r'\D','',x.group(1)))
 return [dict(date=date,**vals)]

# Fearnleys weekly PDFs published by Hellenic Shipping News.
def rates_from_fearnleys():
 import io, urllib.error
 from pypdf import PdfReader
 from datetime import date,timedelta
 now=date.today()
 # Look up the current and two preceding ISO weeks. This tolerates publication delays.
 for offset in (0,7,14):
  d=now-timedelta(days=offset)
  week=d.isocalendar().week
  year=d.isocalendar().year
  page_url=f'https://www.hellenicshippingnews.com/fearnleys-week-{week}-{year}/'
  try:
   req=urllib.request.Request(page_url,headers={'User-Agent':'Mozilla/5.0'})
   with urllib.request.urlopen(req,timeout=25) as r: page=r.read().decode('utf8','ignore')
   links=re.findall(r'href=["\']([^"\']+\.pdf(?:\?[^"\']*)?)["\']',page,re.I)
   links=[htmlmod.unescape(x) for x in links if 'Fearnleys-Weekly-Report' in x]
   if not links:continue
   pdf_url=links[0]
   req=urllib.request.Request(pdf_url,headers={'User-Agent':'Mozilla/5.0'})
   with urllib.request.urlopen(req,timeout=35) as r:
    data=r.read(12000000)
   if not data.startswith(b'%PDF'):continue
   reader=PdfReader(io.BytesIO(data))
   text=' '.join((page.extract_text() or '') for page in reader.pages[:3]);text=re.sub(r'\s+',' ',text)
   date_match=re.search(r'Week\s+\d+\s*[-–]\s*([A-Za-z]+)\s+(\d{1,2}),?\s+(20\d\d)',text,re.I)
   if not date_match:continue
   month,day,yr=date_match.groups()
   report_date=datetime.datetime.strptime(f'{month} {day} {yr}','%B %d %Y').date()
   if (now-report_date).days < -2 or (now-report_date).days > 24:continue
   section=re.search(r'1\s*Year\s*T/C\s*[-–]\s*ECO\s*/\s*SCRUBBER(.*?)(?:VLCCs|1\s*Year\s*T/C\s*Crude)',text,re.I)
   if not section:continue
   part=section.group(1)
   vals={}
   for name in ('VLCC','Suezmax','Aframax'):
    m=re.search(r'\b'+name+r'\b\s*Modern\s*\$?\s*([\d,]{4,})',part,re.I)
    if not m:break
    vals[name.lower()]=int(m.group(1).replace(',',''))
   if len(vals)!=3:continue
   if not (10000 <= vals['vlcc'] <= 400000 and 10000 <= vals['suezmax'] <= 300000 and 10000 <= vals['aframax'] <= 250000):continue
   print('Fearnleys report:',page_url,'PDF:',pdf_url,'date:',report_date.isoformat())
   return [dict(date=report_date.isoformat(),**vals)]
  except Exception as exc:
   print('Could not read',page_url,':',exc)
 return []

def replace_block(text,start,end,rows):
 pattern=r'/\*'+start+r'\*/.*?/\*'+end+r'\*/'
 updated,n=re.subn(pattern,lambda _:'/*'+start+'*/'+json.dumps(rows,separators=(',',':'))+'/*'+end+'*/',text,flags=re.S)
 if n!=1:raise ValueError('Missing HTML marker '+start)
 return updated
def main():
 rates=load('rates_history.json'); stock=load('stock_history.json')
 try:
  new_rates=rates_from_fearnleys()
  if new_rates:rates=merge(rates,new_rates);save('rates_history.json',rates);print('Fearnleys rates updated:',len(rates))
  else:print('No verified new Fearnleys report; previous rates retained')
 except Exception as exc:print('Fearnleys download failed, retained old rates:',exc)
 try:
  fresh=stocks()
  if fresh:stock=merge(stock,fresh);save('stock_history.json',stock)
  print('Stock rows:',len(stock))
 except Exception as e:print('Stock feed unavailable, retained old data:',e)
 try:
  fresh=rates_from_existing()
          if fresh:rates=merge(fresh,rates);save('rates_history.json',rates)
  print('Rate rows:',len(rates))
 except Exception as e:print('Rate parser failed:',e)
 page=(ROOT/'index.html').read_text(encoding='utf8')
 page=replace_block(page,'RATE_DATA_START','RATE_DATA_END',rates)
 page=replace_block(page,'STOCK_DATA_START','STOCK_DATA_END',stock)
 (ROOT/'index.html').write_text(page,encoding='utf8')
if __name__=='__main__':main()
