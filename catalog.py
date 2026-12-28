"""Small source-linked seed catalog; prices, coordinates and durations are planning assumptions."""
from math import radians, sin, cos, asin, sqrt, ceil
import os
import httpx
from functools import lru_cache

UD = "https://www.tourism.rajasthan.gov.in/udaipur.html"
TH = "https://www.tourismthailand.org/Articles/10-things-to-do-in-phuket"

def item(id, name, kind, area, lat, lon, price, tags, source, duration=90, hours=(9,17)):
    return dict(id=id,name=name,kind=kind,area=area,lat=lat,lon=lon,estimated_inr=price,tags=tags.split(),source=source,duration_min=duration,planning_hours=list(hours),price_status="estimated_not_live")

CATALOG = {
 "Udaipur": [
 item("u-h1","Mewar Haveli","hotel","Old City",24.579,73.681,3500,"heritage budget lake central","https://mewarhaveli.com/"),
 item("u-h2","Jagat Niwas Palace","hotel","Old City",24.578,73.681,8000,"heritage romantic lake luxury","https://jagatcollection.com/jagat-niwas-palace/"),
 item("u-a1","City Palace","attraction","Old City",24.576,73.683,500,"heritage history architecture",UD,120),
 item("u-a2","Jagdish Temple","attraction","Old City",24.579,73.683,0,"heritage culture architecture",UD,45),
 item("u-a3","Lake Pichola","attraction","Old City",24.573,73.678,600,"lake romantic sunset relaxed",UD,90,(10,18)),
 item("u-a4","Saheliyon Ki Bari","attraction","North",24.603,73.688,100,"garden relaxed heritage",UD,75),
 item("u-a5","Fateh Sagar Lake","attraction","North",24.603,73.674,0,"lake romantic sunset relaxed",UD,75,(9,19)),
 item("u-a6","Sajjangarh Monsoon Palace","attraction","West",24.593,73.638,300,"heritage views nature",UD,120),
 item("u-a7","Bagore Ki Haveli","attraction","Old City",24.580,73.681,150,"heritage culture history",UD,90),
 item("u-f1","Millets of Mewar","food","Old City",24.579,73.683,650,"vegetarian vegan local","https://milletsofmewar.co.in/",60,(11,21)),
 item("u-f2","Jharokha at Jagat Niwas","food","Old City",24.578,73.681,1100,"vegetarian romantic lake local","https://jagatcollection.com/dining/",60,(12,22)),
 ],
 "Phuket": [
 item("p-h1","The Memory at On On Hotel","hotel","Old Town",7.884,98.389,4000,"heritage budget central","https://www.thememoryhotel.com/"),
 item("p-h2","Sugar Marina Nautical Kata","hotel","Kata",7.810,98.299,6500,"beach romantic relaxed resort","https://www.sugarmarinahotel.com/nautical/"),
 item("p-a1","Phuket Old Town","attraction","Old Town",7.884,98.389,0,"heritage culture architecture food",TH,120),
 item("p-a2","Wat Chalong","attraction","Chalong",7.847,98.337,0,"culture heritage architecture",TH,75),
 item("p-a3","Kata Beach","attraction","Kata",7.820,98.298,0,"beach relaxed romantic",TH,120,(9,18)),
 item("p-a4","Promthep Cape","attraction","Rawai",7.759,98.303,0,"sunset romantic nature views",TH,90,(9,19)),
 item("p-a5","Karon Beach","attraction","Karon",7.841,98.294,0,"beach relaxed nature",TH,120,(9,18)),
 item("p-a6","Rawai Beach","attraction","Rawai",7.774,98.327,0,"beach relaxed local",TH,90,(9,18)),
 item("p-a7","Karon Viewpoint","attraction","Kata",7.798,98.303,0,"views nature romantic",TH,60),
 item("p-f1","The Boathouse Restaurant","food","Kata",7.813,98.299,1600,"vegan vegetarian romantic beach","https://boathouse-phuket.com/dining/the-boathouse-restaurant",60,(12,22)),
 item("p-f2","Thai vegetarian meal (restaurant to verify)","food","Old Town",7.884,98.389,600,"vegetarian vegan budget local",TH,60,(11,21)),
 ]}
AIRPORTS={"Udaipur":"UDR","Phuket":"HKT"}
ORIGINS={"Delhi":"DEL","Mumbai":"BOM","Bengaluru":"BLR","Chennai":"MAA","Kolkata":"CCU","Hyderabad":"HYD","Pune":"PNQ","Ahmedabad":"AMD","Jaipur":"JAI"}

def distance(a,b):
    lat1,lat2=radians(a["lat"]),radians(b["lat"])
    x=sin((lat2-lat1)/2)**2+cos(lat1)*cos(lat2)*sin(radians(b["lon"]-a["lon"])/2)**2
    return 6371*2*asin(sqrt(min(1,x)))

@lru_cache(maxsize=256)
def route_cached(a_lat,a_lon,b_lat,b_lon):
    a,b={"lat":a_lat,"lon":a_lon},{"lat":b_lat,"lon":b_lon}
    if os.getenv("PUBLIC_ROUTING","0")=="1":
        try:
            base=os.getenv("OSRM_BASE","https://router.project-osrm.org").rstrip("/")
            url=f"{base}/route/v1/driving/{a_lon},{a_lat};{b_lon},{b_lat}"
            response=httpx.get(url,params={"overview":"false"},timeout=3).raise_for_status().json()
            r=response["routes"][0]
            return max(5,ceil(r["duration"]/60)+5),"OSRM estimate",round(r["distance"]/1000,1)
        except (httpx.HTTPError,KeyError,IndexError,ValueError):
            pass
    km=distance(a,b)*1.4
    return max(10,ceil(km/22*60)+5),"distance-based estimate",round(km,1)

def route(a,b):
    m,s,k=route_cached(a["lat"],a["lon"],b["lat"],b["lon"])
    return {"minutes":m,"method":s,"km":k}

def rank(items, profile, envelope=None):
    preferences=set(profile.interests+profile.food_preferences+[profile.pace or "",profile.purpose or "",profile.hotel_preference or ""])
    def score(i):
        matches=len(preferences.intersection(i["tags"]))
        price_fit=1 if not envelope else max(0,1-i["estimated_inr"]/max(envelope,1))
        return 3*matches + price_fit
    return sorted(items,key=lambda i:(-score(i),i["estimated_inr"],i["id"]))
