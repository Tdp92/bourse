import os,json,time,re,datetime as dt,urllib.request,urllib.parse,xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
KEY=os.environ["FINNHUB_KEY"].strip()
US="NVDA AMD AVGO MU ARM TSM MSFT GOOGL AMZN META AAPL PLTR CRWD SNOW TSLA RIVN LMT RTX NOC KTOS LLY NVO MRNA CRSP VRTX CEG VST OKLO SMR NEE RKLB ASTS IONQ RGTI COIN HOOD SOFI SHOP UBER NFLX QBTS QUBT NNE LUNR RDW RCAT SOUN BBAI SERV BEAM NTLA RXRX TEM HIMS ENVX EOSE JOBY ACHR".split()
EU=["Airbus","Thales","Dassault Aviation","Safran","Schneider Electric","STMicroelectronics","TotalEnergies","Sanofi","Atos","Eutelsat","Rheinmetall","ASML"]
SMALL={"Exail Technologies":"exail.com","Lumibird":"lumibird.com","2CRSi":"2crsi.com","Nanobiotix":"nanobiotix.com","Valneva":"valneva.com","Inventiva":"inventivapharma.com","Soitec":"soitec.com","Kalray":"kalrayinc.com"}
DOM=dict(zip(EU,"airbus.com thalesgroup.com dassault-aviation.com safran-group.com se.com st.com totalenergies.com sanofi.com atos.net eutelsat.com rheinmetall.com asml.com".split()),**SMALL)
EU+=list(SMALL)
POS=r"contract|deal|acqui|beats|raises|approv|partnership|record|upgrade|contrat|rachat|hausse|commande|partenariat|relève"
NEG=r"lawsuit|downgrade|miss(es|ed)?\b|\bcuts?\b|probe|recall|offering|plunge|chute|enquête|abaisse|perte|amende"
RUM=r"reportedly|rumou?r|sources|in talks|takeover|considering|selon des|rumeur|envisage|pourparlers|\bOPA\b"
OFF=r"pr ?newswire|business ?wire|globe ?newswire|\bsec\b"
NOW=time.time()

def get(url):
    for i in range(3):
        try:
            req=urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0"})
            return urllib.request.urlopen(req,timeout=20).read()
        except Exception as e:
            print("erreur",str(e).replace(KEY,"***")); time.sleep(20)

def fh(path,**p):
    p["token"]=KEY; time.sleep(1.1)
    r=get("https://finnhub.io/api/v1/"+path+"?"+urllib.parse.urlencode(p))
    return json.loads(r) if r else None

def analyse(items):
    """items : [(date, titre, source, lien)]"""
    items=sorted(items,reverse=True)
    score,why=40,[]
    if items:
        days=max(1,(NOW-items[-1][0])/86400)
        n=sum(1 for i in items if NOW-i[0]<172800)
        if days>=4:
            ratio=(n/2)/max((len(items)-n)/(days-2),0.5)
            if ratio>1.3 and n>=3:
                score+=min(20,int((ratio-1)*15)); why.append(f"Articles x{ratio:.1f} en 48 h")
    recent=[i for i in items if NOW-i[0]<259200][:30]
    pos=sum(bool(re.search(POS,i[1],re.I)) for i in recent)
    neg=sum(bool(re.search(NEG,i[1],re.I)) for i in recent)
    rum=sum(bool(re.search(RUM,i[1],re.I)) for i in recent)
    score+=max(-20,min(20,(pos-neg)*3))+min(8,rum*2)
    if pos: why.append(f"{pos} titres positifs")
    if neg: why.append(f"{neg} titres négatifs")
    if rum: why.append(f"{rum} rumeurs")
    news=[{"d":int(d),"t":t,"s":s,"u":u,"k":"Rumeur" if re.search(RUM,t,re.I) else "Officiel" if re.search(OFF,s,re.I) else "Presse"} for d,t,s,u in recent[:5]]
    return score,why,news

def load(f,d):
    try: return json.load(open(f))
    except Exception: return d

stocks=[]
today=dt.date.today()
for s in US:
    raw=fh("company-news",symbol=s,**{"from":str(today-dt.timedelta(14)),"to":str(today)}) or []
    score,why,news=analyse([(n["datetime"],n["headline"],n["source"],n["url"]) for n in raw])
    q=fh("quote",symbol=s) or {}
    pr=fh("stock/profile2",symbol=s) or {}
    cap=pr.get("marketCapitalization") or 0
    ins=(fh("stock/insider-transactions",symbol=s,**{"from":str(today-dt.timedelta(90))}) or {}).get("data",[])
    buys=sum(1 for t in ins if t.get("transactionCode")=="P")
    if buys: score+=min(10,buys*3); why.append(f"{buys} achats de dirigeants")
    rec=fh("stock/recommendation",symbol=s) or []
    if len(rec)>1:
        f=lambda r:(r["strongBuy"]+r["buy"])/max(1,sum(r[k] for k in("strongBuy","buy","hold","sell","strongSell")))
        d=f(rec[0])-f(rec[1])
        if abs(d)>0.02: score+=7 if d>0 else -7; why.append("Analystes plus positifs" if d>0 else "Analystes plus prudents")
    w=((fh("stock/metric",symbol=s,metric="all") or {}).get("metric") or {}).get("5DayPriceReturnDaily")
    if w is not None and w>10: score-=10; why.append(f"Déjà +{w:.0f} % en 5 jours")
    stocks.append({"s":s,"z":"US","nom":pr.get("name",s),"logo":pr.get("logo",""),"cap":cap,"small":0<cap<10000,"score":max(0,min(100,score)),"why":why,"news":news,"p":q.get("c"),"dp":q.get("dp")})

for name in EU:
    xml=get("https://news.google.com/rss/search?"+urllib.parse.urlencode({"q":f'"{name}" action when:14d',"hl":"fr","gl":"FR","ceid":"FR:fr"}))
    items=[]
    if xml:
        for i in ET.fromstring(xml).iter("item"):
            items.append((parsedate_to_datetime(i.findtext("pubDate")).timestamp(),i.findtext("title"),i.findtext("source") or "",i.findtext("link")))
    score,why,news=analyse(items)
    stocks.append({"s":name,"z":"Europe","nom":name,"logo":f"https://www.google.com/s2/favicons?domain={DOM[name]}&sz=64","small":name in SMALL,"score":max(0,min(100,score)),"why":why,"news":news})

hist=load("history.json",[])
price={x["s"]:x.get("p") for x in stocks}
for x in stocks:
    if x.get("p") and x["score"]>=65 and not any(h["s"]==x["s"] and NOW-h["d"]<2592000 for h in hist):
        hist.append({"s":x["s"],"d":int(NOW),"p":x["p"],"score":x["score"]})
for h in hist:
    for j in (7,30):
        if f"r{j}" not in h and NOW-h["d"]>=j*86400 and price.get(h["s"]):
            h[f"r{j}"]=round((price[h["s"]]/h["p"]-1)*100,1)
stocks.sort(key=lambda x:-x["score"])
json.dump(hist,open("history.json","w"))
json.dump({"maj":int(NOW),"stocks":stocks},open("data.json","w"),ensure_ascii=False)
