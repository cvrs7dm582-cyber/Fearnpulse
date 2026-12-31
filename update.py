import json,re,datetime,urllib.request,html as htmlmod
from pathlib import Path
ROOT=Path(__file__).resolve().parent

def load(name):
 p=ROOT/name
 return json.loads(p.read_text(encoding='utf8')) if p.exists() else []
def save(name,rows):
 (ROOT/name).write_text(json.dumps(sorted(rows,key=lambda r:r['date']),ensure_ascii=False,indent=2)+'\n',encoding='utf8')
def merge(old,new):
 d={r['date']:r for r in old};d.update({r['date']:r for r in new});return list(d.values())
def stocks():
 url='https://query1.finance.yahoo.com/v8/finance/chart/FRO.OL?range=1y&interval=1d'
 req=urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0'})
 with urllib.request.urlopen(req,timeout=25) as response: payload=json.load(response)
 item=payload['chart']['result'][0]
 if item['meta'].get('currency')!='NOK':raise ValueError('Unexpected stock currency')
 stamps=item['timestamp']; closes=item['indicators']['quote'][0]['close']
 from zoneinfo import ZoneInfo
 return [{'date':datetime.datetime.fromtimestamp(ts,ZoneInfo('Europe/Oslo')).date().isoformat(),'close':round(float(v),2)} for ts,v in zip(stamps,closes) if v is not None and v>0]
def rates_from_existing():
 path=ROOT/'Frontline_indikator.html'
 if not path.exists():return []
 raw=path.read_text(encoding='utf8'); text=htmlmod.unescape(re.sub(r'<[^>]+>',' ',raw));text=re.sub(r'\s+',' ',text)
 # Match the actual dated report, not today's date, to avoid falsely inventing weekly observations.
 date_match=re.search(r'(?:Report|Rapport)\s*:?\s*(?:Uke|Week)\s*\d+\s*[-–]\s*([A-Za-z]+)\s+(\d{1,2}),?\s+(20\d\d)',text,re.I)
 if not date_match:raise ValueError('Could not identify report date in Frontline_indikator.html')
 month,day,year=date_match.groups();date=datetime.datetime.strptime(f'{month} {day} {year}','%B %d %Y').date().isoformat()
 vals={}
 for segment in ('VLCC','Suezmax','Aframax'):
  m=re.search(r'\b'+segment+r'\s+'+segment+r'\s+Modern\s+([\d\s,]+?)\s+[+−-]?\s*[\d\s,]+\s+uke\b',text,re.I)
  if not m:raise ValueError('Could not parse '+segment+' rate; preserving old history')
  vals[segment.lower()]=float(re.sub(r'[^\d.]','',m.group(1)))
 return [dict(date=date,**vals)]
def replace_block(text,start,end,rows):
 pattern=r'/\*'+start+r'\*/.*?/\*'+end+r'\*/'
 data=json.dumps(rows,ensure_ascii=False,separators=(',',':'))
 updated,n=re.subn(pattern,lambda _: '/*'+start+'*/'+data+'/*'+end+'*/',text,flags=re.S)
 if n!=1:raise ValueError('Missing HTML data marker '+start)
 return updated
def main():
 rates=load('rates_history.json'); stock=load('stock_history.json')
 try:
  fresh=stocks()
  if not fresh:raise ValueError('Empty stock feed')
  stock=merge(stock,fresh);save('stock_history.json',stock)
  print('Stock rows:',len(stock))
 except Exception as e:print('Stock feed unavailable, retained previous data:',e)
 try:
  fresh=rates_from_existing()
  if fresh:rates=merge(rates,fresh);save('rates_history.json',rates);print('Rate rows:',len(rates))
  else:print('No Frontline_indikator.html found; rates unchanged')
 except Exception as e:print('Rate parsing failed; retained previous data:',e)
 page=(ROOT/'index.html').read_text(encoding='utf8')
 page=replace_block(page,'RATE_DATA_START','RATE_DATA_END',rates)
 page=replace_block(page,'STOCK_DATA_START','STOCK_DATA_END',stock)
 (ROOT/'index.html').write_text(page,encoding='utf8')
if __name__=='__main__':main()
