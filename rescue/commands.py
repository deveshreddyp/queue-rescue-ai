"""Bounded commands shared by the text desk and the Voqalize agent."""
import re
import unicodedata
from typing import Literal
from pydantic import BaseModel, Field
from .planner import Scenario, schedule, clock, LANGS, return_window, cover_offer, alternatives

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
    focus: int | None = Field(default=None, ge=1, le=18, strict=True)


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
    t=t.replace("’","'").replace("can not","cannot")
    t=re.sub(r"\b(an?|1) (?:and a half hours?|hour and a half)\b","90 minutes",t)
    t=re.sub(r"\bhalf (?:an? )?hour\b","30 minutes",t)
    person=r'(?:patient|token|रोगी|मरीज|ಪೇಷಂಟ್|ರೋಗಿ|రోగి|పేషెంట్|#|^p)\s*(?:number|no\.?|#)?\s*(\d+)'
    matches=list(re.finditer(person,t))
    if len(matches)>1 or re.search(r"\b(?:don't|do not|never|not yet|ignore|cancel|except|instead of)\b",t):
        return reply("help","Nothing changed. Give one positive instruction at a time.")
    follow=re.search(r"^(?:they|he|she|their|that patient|this patient|them|why|what about them)\b", t)
    if not matches and follow and re.search(r"leave|stay|finish|deadline|declin|refus|transfer|cover|switch|why|their|them",t):
        if not req.focus:
            return reply("help","Which patient? Say a number, for example, explain patient 5.")
        t=f"patient {req.focus} "+t
    m=re.search(person,t)
    if not m and re.search(r"who (?:still )?(?:needs|requires|is|was)|who.*(?:call ?back|left out|unassigned)|which (?:patients?|visits?).*(?:call ?back|unassigned)|show (?:the )?call ?backs?",t):
        if not re.search(r"call[ -]?back|left out|unassigned|missed|call back",t):
            return reply('help',HELP[l])
        missing=[row for row in schedule(s,s.plan)['rows'] if row['start'] is None]
        if not missing:
            return reply('callbacks','All 18 visits fit. No callbacks remain.')
        row=missing[0]
        if len(missing)>1:
            return reply('callbacks',f"{len(missing)} patients need callbacks. Choose a patient number for details.")
        return reply('callbacks',f"Callback: Patient {row['id']}. "+row['reason'],row['id'])
    # What-if questions never alter the preview. Offer a distinct click to adopt.
    if not m and re.search(r"without (?:any )?cover|no cover|cover (?:is )?(?:gone|unavailable)|with cover",t) and re.search(r"what if|how many|could|would|what happens|suppose|what about",t):
        want=bool(re.search(r"\bwith cover",t))
        if want==s.cover:
            return reply("info","This is already the current cover setting. "+str(schedule(s,s.plan)['scheduled'])+" visits fit.")
        alt=alternatives(s)
        return reply('whatif',("With" if want else "Without")+f" cover, {alt['scheduled']} visits fit and {alt['callbacks']} need callbacks. Your preview has not changed.")
    later=re.search(r"\b(?:later (?:time|cover|slot)|try later|later please|that(?:'s| is) too early|next (?:option|time|slot))\b",t)
    cutoff=re.search(r"\b(?:extra|additional|more|spare) (?:cover|slots?|time).*?\b(after|from|before|starting at) (.+)$",t)
    from_start=re.fullmatch(r"(?:reset|clear) (?:the )?(?:cover search|cover limit)[.!? ]*",t)
    if not m and (later or cutoff or from_start or re.search(r"(?:find|extra|more|minimum|another|request|add|offer|preview|need|spare|borrow).*\b(?:cover|slots?|capacity|help|minutes of cover)\b|cover options|can(?:not|'t) (?:come|return|get) (?:back )?(?:any )?earl|अतिरिक्त समय|ಹೆಚ್ಚುವರಿ ಸಮಯ|అదనపు సమయం",t)):
        if from_start:
            s.request_from=0
        elif cutoff:
            time=re.fullmatch(r"(\d{1,2})(?:[:. ](\d{2}))?\s*(pm)?[.!? ]*",cutoff[2])
            if (not time or int(time[2] or 0)>59 or not 1<=int(time[1])<=17 or
                    (cutoff[1]=='before' and not re.search(r'\bno (?:extra|additional|more|spare)',t))):
                return reply('help',"Try find extra cover from 1 PM.")
            boundary=int(time[1])%12*60+int(time[2] or 0)+(cutoff[1]=='after')
            if boundary>300:
                return reply('help',"The clinic closes at 5 PM.")
            s.request_from=boundary
        elif later and not re.search(r"\d",t):
            previous=cover_offer(s)
            if not previous['slots']:
                return reply('cover',previous['reason'])
            s.request_from=previous['slots'][0]+15
        elif re.search(r"\b(?:without|no|remove|disable|less)\b",t):
            return reply('help',"Nothing changed. Ask for extra cover or say turn off cover.")
        # One bounded compound instruction, e.g. "two hours late, find extra cover".
        elif re.search(r"\d",t):
            split=re.split(r"\s*(?:,| and | then |[.?!] )\s*",t,maxsplit=1)
            if len(split)!=2 or not re.search(r"late|delay|behind",split[0]) or re.search(r"\d",split[1]):
                return reply("help","Set the delay first, then ask for extra cover.")
            first=interpret(Request(scenario=s,command=split[0],lang=req.lang))
            if first["action"]!="preview":
                return reply('help',HELP[l])
            s=Scenario(**first['scenario'])
        offer=cover_offer(s)
        if not offer['slots']:
            return reply("cover",offer['reason'])
        count=len(offer['slots'])
        slot=clock(offer['slots'][0])
        n=offer['scheduled']
        intro=slot if count==1 else f"First slot: {slot}"
        words=[f"{intro}. {n} visits would fit. Ask Dr Meera for {count*15} extra minutes. Say try later for another option.",
            f"ಮೊದಲ ಹೆಚ್ಚುವರಿ ಸಮಯ {slot}. {n} ಭೇಟಿಗಳು ಸಾಧ್ಯ. ಪರದೆಯ ಮೇಲೆ ಪರಿಶೀಲಿಸಿ.",
            f"మొదటి అదనపు సమయం {slot}. {n} మందికి సమయం ఉంది. తెరపై సమీక్షించండి.",
            f"पहला अतिरिक्त समय {slot} है। {n} मुलाकातें संभव हैं। स्क्रीन पर जाँच करें।"]
        return reply("cover",words[l])
    if re.search(r"^(?:what if|suppose|would |should |could |can (?:we|i) )",t) and not re.search(r"fit (?:all|everyone)|compare|explain|show|when",t):
        return reply("help","Try what if there is no cover. Other changes need an explicit instruction.")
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
        if re.search(r'\b(?:and|or|also)\b.*(?:\d|lock|transfer|cover|limit|deadline)|\b(?:not|neither|do so)\b',t):
            return reply('help',"Nothing changed. Give one clear patient instruction.")
        if re.search(r"declin|refus|cannot (?:switch|transfer|see)|can't (?:switch|transfer|see)|no transfer|original doctor only|won't transfer|doesn't want",t) and re.search(r"transfer|cover|switch|meera|original doctor",t):
            if patient not in s.declined:
                s.declined.append(patient)
        elif re.search(r"(?:accepts?|allows?|open to|can) (?:a |the )?(?:cover|transfer|switch)",t):
            s.declined=[i for i in s.declined if i!=patient]
        elif re.search('unlock|unpin',t):
            s.locked=[i for i in s.locked if i!=patient]
        elif re.search(r'\b(?:lock|pin)\b|keep the time',t):
            if patient not in s.locked:
                s.locked.append(patient)
        elif re.search(r"(?:remove|clear).*?(?:deadline|limit)",t):
            s.deadlines.pop(key,None)
        elif re.search(r'leave|before|finish|by |stay until|पहले|बजे|ಒಳಗೆ|ಗಂಟೆ|లోపు|గంట|deadline',t):
            time=re.search(r'(?<![\d:-])(\d{1,2})(?:[:. ](\d{2}))?\s*(am|pm)?[.!? ]*$',t[m.end():])
            if not time or time[3]=='am' or int(time[2] or 0)>59 or not 1<=int(time[1])<=17:
                return reply("help","Give a departure time between noon and 5 PM.")
            end=int(time[1])%12*60+int(time[2] or 0)
            if end>300:
                return reply("help","The clinic closes at 5 PM.")
            s.deadlines[key]=end
        elif re.search("why|explain|show|when|details|what about them|क्यों|ಏಕೆ|ఎందుకు",t):
            action="detail"
        else:
            return reply("help","Try ‘Explain patient 14’ or ‘Patient 14 must leave by 4 PM’.")
    elif re.fullmatch(r"(?:please )?(?:requeue|replan|recalculate|reschedule|rearrange) (?:everything|everyone|all (?:the )?(?:visits|appointments)|(?:the )?(?:queue|schedule))[.!? ]*",t):
        # The caller wants a fresh plan, not permission to apply appointments.
        # Show the existing alternatives without changing constraints or bookings.
        action="compare"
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
        slot=clock(r['start']) if r['start'] is not None else 'callback'
        if r['declined']:
            slot+=". Transfer declined"
        msg=[f"Patient {patient}, {slot}. {r['reason']}",f"ರೋಗಿ {patient}, {slot}. "+msg,f"రోగి {patient}, {slot}. "+msg,f"मरीज {patient}, {slot}. "+msg][l]
    elif l==0:
        if action=="compare":
            msg=f"Balanced fits {schedule(s,'balanced')['scheduled']} visits. First available: {schedule(s,'greedy')['scheduled']}. Same doctor: {schedule(s,'continuity')['scheduled']}. Review the options on screen."
        elif action=="messages":
            msg="Here are the drafts. No messages have been sent."
        elif action=="review":
            msg+=" Review the changes and tap to apply."
        else:
            msg=f"With a {s.delay}-minute delay, "+msg
    return reply(action,msg,patient)

