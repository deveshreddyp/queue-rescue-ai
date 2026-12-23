"""Run from sentry-lab with python bookings.py /path/to/daily.zip."""
import csv,datetime as dt,hashlib,io,json,statistics as st,sys,zipfile
from pathlib import Path
from collections import defaultdict
URL='https://files.digital.nhs.uk/BF/BE560D/Appointments_GP_Daily_CSV_Mar_26.zip'
def read(path):
    assert hashlib.sha256(Path(path).read_bytes()).hexdigest()=='d9cd62733b77dc40ff7e02390778c73a9051cff377de7df391eb0d9b9a3d69ad'
    groups=defaultdict(lambda:defaultdict(int))
    with zipfile.ZipFile(path) as z:
        for month in ('Feb','Mar'):
            with z.open(f'SUB_ICB_LOCATION_CSV_{month}_26.csv') as f:
                for r in csv.DictReader(io.TextIOWrapper(f,encoding='utf-8-sig')):
                    if (r['HCP_TYPE'],r['APPT_MODE'],r['TIME_BETWEEN_BOOK_AND_APPT'])!=('GP','Face-to-Face','Same Day'):continue
                    day=dt.datetime.strptime(r['Appointment_Date'],'%d%b%Y').date()
                    groups[r['SUB_ICB_LOCATION_CODE']][day]+=int(r['COUNT_OF_APPOINTMENTS'])
    return groups
def history(day):
    return [day-dt.timedelta(days=i) for i in [1,3 if day.weekday()==0 else 1,7,14,21,28]]
def evaluate(groups,calendar=True):
    days=[dt.date(2026,3,i) for i in range(1,32) if dt.date(2026,3,i).weekday()<5]
    needed={d for day in days for d in [day,*history(day)[0 if calendar else 1:]]}
    rows=[]
    for code,g in sorted(groups.items()):
        if not needed.issubset(g): continue
        for d in days:
            past=history(d)
            assert max(past)<d
            yesterday,weekday,*matching=[g.get(p) for p in past]
            rows.append([code,d.day,g[d],yesterday,weekday,st.median(matching),matching])
    return dict(available=len(groups),days=[d.day for d in days],rows=rows)
if __name__=='__main__':
    groups=read(sys.argv[1])
    extra=evaluate(groups,False)['rows']
    print('Secondary',len(extra),sum(r[2] for r in extra),[st.mean(abs(r[i]-r[2]) for r in extra) for i in (4,5)],sum(abs(r[5]-r[2])<abs(r[4]-r[2]) for r in extra))
    data=evaluate(groups)
    print(data['available'],len(data['rows']),len(data['days']))
    for rows in [data['rows'],[r for r in data['rows'] if r[1]%7==2],[r for r in data['rows'] if r[1]%7!=2]]:
        if not rows:continue
        print(len(rows),sum(r[2] for r in rows),[st.mean(abs(r[i]-r[2]) for r in rows) for i in (3,4,5)])
        print([sum((abs(r[5]-r[2])>abs(r[4]-r[2]))-(abs(r[5]-r[2])<abs(r[4]-r[2]))==s for r in rows) for s in (-1,0,1)])
    Path('bookings.json').write_text(json.dumps(data,separators=(',',':')))
