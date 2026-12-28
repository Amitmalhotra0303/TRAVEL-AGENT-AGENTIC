from datetime import date,timedelta
from math import ceil
from copy import deepcopy
from .catalog import CATALOG, ORIGINS, AIRPORTS, rank, route
from .models import Profile

def defaults(profile):
    p=profile.model_copy(deep=True); assumptions=[]
    if p.destination is None and ("beach" in p.interests or (p.budget_inr or 0)>=120000):
        p.destination="Phuket"; assumptions.append("destination: suggested Phuket based on beach interests or budget")
    for k,v in {"origin":"Delhi","destination":"Udaipur","start_date":date.today()+timedelta(days=30),"duration_days":4,"travellers":2,"budget_inr":60000,"pace":"balanced"}.items():
        if getattr(p,k) is None:
            if k=="budget_inr" and p.destination=="Phuket": v=150000
            setattr(p,k,v); assumptions.append(f"{k}: assumed {v}")
    return p,assumptions

def flight_options(p):
    base=4500 if p.destination=="Udaipur" else 14500
    code=ORIGINS.get(p.origin)
    if not code: raise ValueError("Origin not in demo flight catalog. Choose Delhi, Mumbai, Bengaluru, Chennai, Kolkata, Hyderabad, Pune, Ahmedabad or Jaipur.")
    dest=AIRPORTS[p.destination]
    if code==dest: raise ValueError("Origin and destination must differ.")
    routes={
        ("DEL","UDR"): [("IndiGo", "https://www.goindigo.in/press-releases/indigo-enhances-udaipur-connectivity-with-daily-direct-flights.html"),("Air India","https://www.airindia.com/en-in/book-flights/delhi-to-udaipur-flights")],
        ("DEL","HKT"): [("IndiGo","https://www.goindigo.in/international-flights/delhi-to-phuket-flights.html"),("Air India","https://www.airindia.com/en/book-flights/delhi-to-phuket-flights")]
    }
    candidates=routes.get((code,dest),[("Economy fare search","https://www.google.com/travel/flights"),("Flexible fare search","https://www.google.com/travel/flights")])
    return [{"id":f"flight-{i}","name":f"{name}: {code} ↔ {dest}","outbound":p.start_date.isoformat(),
        "return":(p.start_date+timedelta(days=p.duration_days-1)).isoformat(),"estimated_inr":2*base*p.travellers+i*1500*p.travellers,
        "price_status":"estimated_not_live","source":source,"note":"Candidate carrier/route only; dates, schedule, connections, seats and fare must be checked on source."}
        for i,(name,source) in enumerate(candidates)]

def make_day(index,p,hotel,activities,food):
    day={"day":index,"date":(p.start_date+timedelta(days=index-1)).isoformat(),"activities":[],"food":deepcopy(food),"note":""}
    if index==1: day["note"]="Arrival and check-in; schedule after flight confirmation."; start=15*60
    elif index==p.duration_days: day["note"]="Check-out and airport transfer; allow a flight-dependent buffer."; return day
    else: start=9*60+30
    last=hotel; time=start
    for a in activities:
        leg=route(last,a); time=max(time+leg["minutes"],a["planning_hours"][0]*60)
        if time>=12*60 and time<13*60+30: time=13*60+30
        end=time+a["duration_min"]
        if end>min(a["planning_hours"][1]*60,18*60+30): continue
        stop=deepcopy(a); stop.update(start=f"{time//60:02}:{time%60:02}",end=f"{end//60:02}:{end%60:02}",travel_from_previous=leg)
        day["activities"].append(stop); time=end+20; last=a
    day["note"] += " Opening hours are planning windows, not confirmed; verify before travel."
    return day

def totals(plan):
    p=plan["profile"]; n=p["travellers"]; d=p["duration_days"]
    costs={"flights":plan["flight_options"][0]["estimated_inr"],"hotel":plan["hotel"]["estimated_inr"]*(d-1)*ceil(n/2),
           "activities":sum(a["estimated_inr"]*n for day in plan["days"] for a in day["activities"]),
           "food":sum(day["food"]["estimated_inr"]*n+500*n for day in plan["days"]),
           "local_transport":d*(1000 if p["destination"]=="Udaipur" else 1800)}
    costs["contingency"]=ceil(sum(costs.values())*.08)
    plan["costs_inr"]=costs; plan["estimated_total_inr"]=sum(costs.values()); plan["within_budget"]=plan["estimated_total_inr"]<=p["budget_inr"]
    plan["warnings"]=["All prices are INR estimates, not live quotes or availability. Hotel room occupancy, dietary needs and attraction hours require verification.",
     "Flight schedules, transfers and meal hours must be confirmed before travel; visa/insurance not included. Meal allocation includes a daily allowance beyond the listed restaurant."]
    if not plan["within_budget"]: plan["warnings"].append("Estimate exceeds budget; no feasible booking implied. Consider cheaper accommodation, dates or fewer days.")
    validate(plan)
    return plan

def validate(plan):
    allowed={i["id"]:i for i in CATALOG[plan["profile"]["destination"]]}
    if plan["hotel"]["id"] not in allowed or allowed[plan["hotel"]["id"]]["kind"]!="hotel": raise ValueError("Unknown hotel")
    if len(plan["days"])!=plan["profile"]["duration_days"]: raise ValueError("Invalid duration")
    for day in plan["days"]:
        last=0
        for a in day["activities"]:
            if a["id"] not in allowed or allowed[a["id"]]["kind"]!="attraction": raise ValueError("Unknown attraction")
            st,en=[int(t[:2])*60+int(t[3:]) for t in (a["start"],a["end"])]
            lo,hi=allowed[a["id"]]["planning_hours"]
            if st<last or st<lo*60 or en>hi*60 or en<=st: raise ValueError("Invalid schedule")
            last=en
        if day["food"]["id"] not in allowed or allowed[day["food"]["id"]]["kind"]!="food": raise ValueError("Unknown food")

def plan_trip(profile, version=1):
    p,assumptions=defaults(profile)
    if p.destination not in CATALOG: raise ValueError("Demo supports Udaipur and Phuket (Thailand). Choose one or request an open-ended suggestion.")
    if p.start_date<date.today(): raise ValueError("Please choose a future travel date.")
    flights=flight_options(p)
    items=CATALOG[p.destination]
    hotel_budget=max(1,(p.budget_inr-flights[0]["estimated_inr"])*.55/max(1,p.duration_days-1)/ceil(p.travellers/2))
    hotels=rank([i for i in items if i["kind"]=="hotel"],p,hotel_budget)
    affordable=[h for h in hotels if h["estimated_inr"]<=hotel_budget]
    hotel=(affordable or sorted(hotels,key=lambda h:h["estimated_inr"]))[0]
    attractions=rank([i for i in items if i["kind"]=="attraction"],p)
    food=[i for i in items if i["kind"]=="food"]
    if p.food_preferences: food=[i for i in food if all(t in i["tags"] for t in p.food_preferences)] or food
    limit={"relaxed":2,"balanced":3,"packed":4}[p.pace]
    days=[]; remaining=attractions.copy()
    for day in range(1,p.duration_days+1):
        selected=[]
        for _ in range(0 if day==p.duration_days else 1 if day==1 else limit):
            if not remaining: break
            if selected:
                chosen=min(remaining,key=lambda i:route(selected[-1],i)["minutes"]-8*len(set(i["tags"])&set(p.interests)))
            else: chosen=remaining[0]
            selected.append(chosen); remaining.remove(chosen)
        area_anchor=selected[-1] if selected else hotel
        restaurant=min(food,key=lambda i:route(area_anchor,i)["minutes"]-12*len(set(i["tags"])&set(p.food_preferences)))
        entry=make_day(day,p,hotel,selected,restaurant)
        for a in selected:
            if a["id"] not in {x["id"] for x in entry["activities"]}: remaining.append(a)
        if not entry["activities"] and day not in (1,p.duration_days): entry["note"]="Free day; enjoy leisure at your hotel or explore nearby at your own pace."
        days.append(entry)
    return totals({"version":version,"profile":p.model_dump(mode="json"),"assumptions":assumptions,"hotel":hotel,"hotel_options":hotels,"flight_options":flights,"days":days,"price_status":"estimated_not_live"})

def edit_trip(plan,turn):
    new=deepcopy(plan); p=Profile.model_validate(new["profile"])
    if turn.edit=="cheaper":
        cheaper=[h for h in new["hotel_options"] if h["estimated_inr"]<new["hotel"]["estimated_inr"]]
        if not cheaper: raise ValueError("Current hotel is the cheapest in the demo catalog.")
        new["hotel"]=min(cheaper,key=lambda h:h["estimated_inr"])
        new["days"]=[make_day(d["day"],p,new["hotel"],d["activities"],d["food"]) for d in new["days"]]
    elif turn.day and 1<=turn.day<=len(new["days"]) and turn.edit in ("lighter","sunset"):
        d=new["days"][turn.day-1]
        if turn.day==p.duration_days: raise ValueError("Departure day is reserved for transfer.")
        activities=d["activities"]
        if turn.edit=="lighter": activities=activities[:max(0,len(activities)-1)]
        else:
            used={a["id"] for x in new["days"] if x["day"]!=turn.day for a in x["activities"]}
            choices=[a for a in CATALOG[p.destination] if a["kind"]=="attraction" and "sunset" in a["tags"] and a["id"] not in used and a["id"] not in {b["id"] for b in activities}]
            if not choices: raise ValueError("No additional unused sunset candidate.")
            activities=activities[:1]+choices[:1]
        new["days"][turn.day-1]=make_day(turn.day,p,new["hotel"],activities,d["food"])
    else: raise ValueError("Specify a day to lighten or add sunset, or ask for a cheaper hotel.")
    new["version"]+=1
    return totals(new)
