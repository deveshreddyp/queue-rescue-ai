"""Audit a fixed 15-minute scheduling assumption against NHS England aggregate data."""
from collections import Counter
import csv, hashlib, io, json, zipfile, sys
from pathlib import Path

URL='https://files.digital.nhs.uk/EF/03CD57/Appointments_GP_Actual_Duration_CSV_Mar_26.zip'
SHA='4c69d84daa91edea0fd28f27998ae3422cd109b251ec5de52e18f93ba0ef917d'
BANDS=['1-5 Minutes','6-10 Minutes','11-15 Minutes','16-20 Minutes','21-30 Minutes','31-60 Minutes','Unknown / Data Quality']
LIMITS=[5,10,15,20,30,60]
OUT=Path(__file__).with_name('results')/'duration.json'

def fit(needed,window):
    if type(needed) is not int or not 1<=needed<=60: return 'review'
    return 'within' if needed<=window else 'too_long'

def summarize(days):
    n=[sum(day[i] for day in days) for i in range(7)]
    return dict(days=days,counts=n,known=sum(n[:6]),total=sum(n),
        limits={str(w):[sum(n[:i+1]),sum(n[i+1:6]),n[-1]] for i,w in enumerate(LIMITS)})

def aggregate(data):
    if hashlib.sha256(data).hexdigest()!=SHA: raise ValueError('Archive changed')
    days=[Counter() for _ in range(31)]
    with zipfile.ZipFile(io.BytesIO(data)) as z, z.open('Actual_Duration_CSV_Mar_26.csv') as f:
        for row in csv.DictReader(io.TextIOWrapper(f,encoding='utf-8-sig')):
            date=row['Appointment_Date']
            if not date.endswith('MAR2026'): continue
            cat=row['ACTUAL_DURATION']
            if cat not in BANDS: raise ValueError(cat)
            days[int(date[:2])-1][cat]+=int(row['COUNT_OF_APPOINTMENTS'])
    assert all(len(day)==7 for day in days)
    return summarize([[day[b] for b in BANDS] for day in days])

if __name__=='__main__':
    if '--fetch' in sys.argv:
        from urllib.request import urlopen
        with urlopen(URL,timeout=90) as r: raw=r.read()
        data=aggregate(raw)
    elif len(sys.argv)>1:
        data=aggregate(Path(sys.argv[1]).read_bytes())
    else: data=summarize(json.loads(OUT.read_text())['days'])
    if '--record' in sys.argv: OUT.write_text(json.dumps(data,separators=(',',':'))+'\n')
    assert data==json.loads(OUT.read_text())
    assert [fit(t,15) for t in (15,16,0,None,True)]==['within','too_long','review','review','review']
    assert all(sum(row)==data['total'] for row in data['limits'].values())
    print(data['total'],data['known'],data['limits']['15'],data['limits']['15'][1]/data['known'])
