"""Bounded commands shared by the text desk and the Voqalize agent."""
import re
import unicodedata
from typing import Literal
from pydantic import BaseModel, Field
from .planner import Scenario, schedule, clock, LANGS, return_window

Language = Literal["en","kn","te","hi"]
GREET = ["Tell me the delay or ask me to compare plans.", "ತಡ ಎಷ್ಟು ಎಂದು ಹೇಳಿ ಅಥವಾ ಯೋಜನೆಗಳನ್ನು ಹೋಲಿಸಿ.", "ఆలస్యం ఎంత చెప్పండి లేదా ప్రణాళికలను పోల్చండి.", "देरी बताइए या योजनाओं की तुलना कीजिए।"]
HELP = ["Try a delay in minutes, patient 14 must leave by 4 PM, or compare plans.",
        "ನಿಮಿಷಗಳಲ್ಲಿ ತಡ ಹೇಳಿ ಅಥವಾ ಯೋಜನೆಗಳನ್ನು ಹೋಲಿಸಿ.", "నిమిషాల్లో ఆలస్యం చెప్పండి లేదా ప్రణాళికలను పోల్చండి.", "मिनटों में देरी बताइए या योजनाओं की तुलना कीजिए।"]
WORDS = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty".split()
NUM = {w:str(i) for i,w in enumerate(WORDS)}
NUM.update(dict(thirty="30",forty="40",fifty="50",sixty="60",seventy="70",eighty="80",ninety="90",नब्बे="90",साठ="60",तीस="30"))
NUM.update({"ತೊಂಬತ್ತು":"90","ಅರವತ್ತು":"60","ಮೂವತ್ತು":"30","తొంభై":"90","అరవై":"60","ముప్పై":"30"})

class Request(BaseModel):
    scenario: Scenario = Field(default_factory=Scenario)
    command: str = Field(default="", max_length=280)
    lang: Language = "en"


def interpret(req):
    s = req.scenario.model_copy(deep=True)
    l = LANGS.index(req.lang)
    t = req.command.lower().strip().replace("p.m.","pm").replace("a.m.","am")
    t = ''.join(str(unicodedata.decimal(c,c)) for c in t)
    t = re.sub(r'\b[a-z]+\b',lambda m:NUM.get(m[0],m[0]),t)
    for word,val in NUM.items():
        if not word.isascii():
            t=t.replace(word,val)
    # Speech recognition can spell out times, e.g. "forty-five minutes".
    t = re.sub(r'\b([2-9]0)[ -]([1-9])\b',lambda m:str(int(m[1])+int(m[2])),t)
    def reply(action,text,patient=None):
        return dict(scenario=s.model_dump(),action=action,text=text,patient=patient)
    if not t:
        return reply("view","")
    action = "preview"
    patient = None
    m = re.search(r'(?:patient|token|रोगी|मरीज|ಪೇಷಂಟ್|ರೋಗಿ|రోగి|పేషెంట్|#|^p)\s*(?:number|no\.?|#)?\s*(\d+)',t)
    if re.search(r'latest return|return window|when (?:must|should|does|can).*doctor.*(?:back|return)|how (?:early|soon|late).*doctor|(?:fit|save|see) (?:everyone|all)|avoid (?:the |a |all )?call[ -]?backs?|rescue (?:the )?queue',t):
        window=return_window(s)
        limit=window['latest']
        if limit is None:
            return reply("window","Even a noon start leaves a callback. Check departure limits and locked times.")
        shift=s.delay-limit
        extra=(f"That is {shift} minutes earlier than expected." if shift>0
               else f"There are {-shift} minutes to spare." if shift<0 else "There is no time to spare.")
        return reply("window",f"The doctor must be back by {clock(limit)} to fit all 18 visits. {extra}")
    if m:
        patient=int(m[1])
        if not 1<=patient<=18:
            return reply("help","Choose a patient number from 1 to 18.")
        key=str(patient)
        if re.search('unlock|unpin',t):
            s.locked=[i for i in s.locked if i!=patient]
        elif re.search('lock|pin|keep the time',t):
            if patient not in s.locked:
                s.locked.append(patient)
        elif re.search("remove|clear",t):
            s.deadlines.pop(key,None)
        elif re.search(r'leave|before|finish|by |पहले|बजे|ಒಳಗೆ|ಗಂಟೆ|లోపు|గంట|deadline',t):
            time=re.search(r'(\d{1,2})(?:[:. ](\d{2}))?\s*(am|pm)?',t[m.end():])
            if not time or time[3]=='am' or int(time[2] or 0)>59 or not 1<=int(time[1])<=17:
                return reply("help","Give a departure time between noon and 5 PM.")
            end=int(time[1])%12*60+int(time[2] or 0)
            if end>300:
                return reply("help","The clinic closes at 5 PM.")
            s.deadlines[key]=end
        elif re.search("why|explain|show|when|details|क्यों|ಏಕೆ|ఎందుకు",t):
            action="detail"
        else:
            return reply("help","Try ‘Explain patient 14’ or ‘Patient 14 must leave by 4 PM’.")
    elif re.search('compare|difference|options|तुलना|ಹೋಲಿಸಿ|పోల్చ',t):
        action="compare"
    elif re.search("undo|revert|वापस|ರದ್ದು|వెనక్కి",t):
        return reply("undo",["Review the previous plan before restoring it.","ಹಿಂದಿನ ಯೋಜನೆಯನ್ನು ಪರಿಶೀಲಿಸಿ.","మునుపటి ప్రణాళికను చూడండి.","पिछली योजना की समीक्षा करें।"][l])
    elif re.search('message|notif|draft|संदेश|ಸಂದೇಶ|సందేశ',t):
        action="messages"
    elif re.search("review|apply|confirm|approve|commit|अनुमोदन|ಪರಿಶೀಲಿಸಿ|సమీక్ష",t):
        action="review"
    elif re.search('no cover|disable cover|turn off cover|without cover',t):
        s.cover=False
    elif re.search('allow cover|enable cover|use cover',t):
        s.cover=True
    elif re.search('balance|संतुलित|ಸಮತೋಲನ|సమతుల్య',t):
        s.plan='balanced'
    elif re.search('same doctor|continuity|original doctor',t):
        s.plan='continuity'
    elif re.search('minimal|stable|fewest|minimum|fewer changes',t):
        s.plan='stable'
    elif re.search(r'delay|late|running behind|तत्काल|देरी|देर|ತಡ|ವಿಳಂಬ|ఆలస్యం|minutes?|hours?|\bhrs?\b|\bmins?\b',t):
        if re.search(r'[-−]\s*\d|\b(?:negative|minus|half|quarter|not|cancel|or|hundred)\b|no delay|\d[.:]\d',t):
            return reply("help",HELP[l])
        t=re.sub(r'\b(an? )hour\b','1 hour',t)
        mixed=re.search(r'\b(\d+)\s*(?:hours?|hrs?)\s*(?:and\s+)?(\d+)\s*min',t)
        if mixed:
            if int(mixed[2])>=60:
                return reply("help",HELP[l])
            t=t[:mixed.start()]+str(int(mixed[1])*60+int(mixed[2]))+' min'+t[mixed.end():]
        if len(re.findall(r'\d+', t))!=1:
            return reply("help",HELP[l])
        m=re.search(r'(?<![\d.])(\d+)\s*[- ]?(min|hour|hr|मिनट|निमिष|ನಿಮಿಷ|నిమిష|గంట|ಗಂಟೆ|घंट)',t)
        if not m:
            return reply("help",HELP[l])
        delay=int(m[1])*(60 if m[2] in ('hour','hr','గంట','ಗಂಟೆ','घंट') else 1)
        if delay>300:
            return reply("help","The delay must be between 0 and 300 minutes.")
        s.delay=delay
    elif "arrived" not in t and "checked in" not in t:
        return reply("help",HELP[l])
    if "arrived" in t or "checked in" in t:
        s.protect=not bool(re.search("unlock|release|unprotect",t))
    result=schedule(s,s.plan)
    n,c=result['scheduled'],result['callbacks']
    msg=[f"{n} {'visit fits' if n==1 else 'visits fit'}. {c} {'needs' if c==1 else 'need'} a callback.",f"{n} ಭೇಟಿಗಳು ಸಾಧ್ಯ. {c} ಜನರಿಗೆ ಕರೆ ಮಾಡಬೇಕು.",f"{n} మందికి సమయం ఉంది. {c} మందికి ఫోన్ చేయాలి.",f"{n} मुलाकातें संभव हैं। {c} लोगों को फोन करना होगा।"][l]
    if patient:
        r=result['rows'][patient-1]
        slot=clock(r['start']) if r['start'] is not None else '—'
        msg=[f"Patient {patient}, {slot}. {r['reason']}",f"ರೋಗಿ {patient}, {slot}. "+msg,f"రోగి {patient}, {slot}. "+msg,f"मरीज {patient}, {slot}. "+msg][l]
    elif l==0:
        if action=="compare":
            msg=f"With the same staff, first available fits {schedule(s,'greedy')['scheduled']} visits. Balanced fits {schedule(s,'balanced')['scheduled']}. The original doctor alone fits {schedule(s,'continuity')['scheduled']}."
        elif action=="messages":
            msg="Here are the drafts. No messages have been sent."
        elif action=="review":
            msg+=" Review the changes and tap to apply."
        else:
            msg=f"With a {s.delay}-minute delay, "+msg
    return reply(action,msg,patient)

