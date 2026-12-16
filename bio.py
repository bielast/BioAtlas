"""BioAtlas - shared scientific name, occurrence and bibliography services."""
import re, html, time, unicodedata
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote
import requests

GB="https://api.gbif.org/v1/"
cache={}
UA="BioAtlasMCP/1.3 (local natural history assistant; https://github.com/modelcontextprotocol) requests"
def get(url,**params):
    key=(url,str(params))
    if key in cache and time.monotonic()-cache[key][0]<3600:
        return cache[key][1]
    r=requests.get(url,params=params,headers={"User-Agent":UA},timeout=(4,10))
    r.raise_for_status()
    data=r.json()
    if len(cache)>=80: cache.pop(next(iter(cache)))
    cache[key]=(time.monotonic(),data)
    return data

def parallel(tasks):
    def run(k):
        try: return k,tasks[k](),None
        except Exception as e: return k,None,type(e).__name__+" "+str(getattr(getattr(e,"response",None),"status_code",""))
    with ThreadPoolExecutor(5) as pool:
        rows=list(pool.map(run,tasks))
    return {k:v for k,v,e in rows if not e},{k:e for k,v,e in rows if e}

def pick(d,fields):
    return {k:d[k] for k in fields.split() if d.get(k)!=None}

def resolve(name,kingdom=""):
    name=" ".join(name.split())
    m=get(GB+"species/match",name=name,strict="true",verbose="true",**({"kingdom":kingdom} if kingdom else {}))
    exact=[x for x in [m]+m.get("alternatives",[]) if x.get("matchType")=="EXACT" and
        (not kingdom or x.get("kingdom","").lower()==kingdom.lower())]
    authored=[x for x in exact if x["scientificName"].casefold()==name.casefold()]
    if authored:exact=authored
    choices={x.get("acceptedUsageKey",x.get("usageKey")):x for x in reversed(exact) if x.get("status") in ("ACCEPTED","SYNONYM","HETEROTYPIC_SYNONYM","HOMOTYPIC_SYNONYM")}
    if len(choices)!=1 or m.get("matchType")!="EXACT":
        return dict(query=name,status="ambiguous_or_unresolved",choices=[pick(x,"usageKey scientificName rank kingdom family status") for x in exact[:8]],reason=m.get("note","No exact match"))
    key,x=next(iter(choices.items()))
    a=get(GB+"species/"+str(key)) if x.get("acceptedUsageKey") else x
    if (a.get("taxonomicStatus") or a.get("status"))!="ACCEPTED" or not a.get("canonicalName"):
        return dict(query=name,status="unresolved")
    return dict(query=name,status="resolved",matched=x["scientificName"],matched_name=x.get("canonicalName",name),relation=x["status"],key=key,
        source=f"https://www.gbif.org/species/{key}",**pick(a,"canonicalName scientificName rank kingdom phylum class order family genus species"))

def photos(t,limit,country):
    k=t["key"]
    extra={"country":country.upper()} if country else {}
    data=get(GB+"occurrence/search",taxonKey=k,mediaType="StillImage",limit=30,**extra)
    out=[]
    for row in data["results"]:
        if row.get("occurrenceStatus")=="ABSENT":continue
        if row.get("acceptedTaxonKey")!=k and not (t["rank"]=="SPECIES" and row.get("speciesKey")==k):continue
        for media in row.get("media",[]):
            url=media.get("identifier","")
            if media.get("type")!="StillImage" or not url.startswith(("https://","http://")):continue
            if any(z["url"]==url for z in out): continue
            out.append(dict(url=url,record="https://www.gbif.org/occurrence/"+str(row["key"]),
                label=row.get("acceptedScientificName",row.get("scientificName")),country=row.get("countryCode"),
                credit=media.get("creator") or media.get("rightsHolder"),license=media.get("license","unknown"),
                basis=row.get("basisOfRecord")))
            break
        if len(out)>=limit:break
    return out

def clean(s):
    return " ".join(unicodedata.normalize("NFKC",html.unescape(re.sub("<[^>]*>","",s or ""))).split())

def bibliography(name,topic,limit):
    def oa():
        params={"filter":'title.search:"'+name+'"',"per_page":25}
        if topic: params["search"]=topic
        for r in get("https://api.openalex.org/works",**params)["results"]:
            if r.get("is_retracted"):continue
            yield dict(title=clean(r.get("title")),year=r.get("publication_year"),doi=r.get("doi"),source=r["id"],
                journal=((r.get("primary_location") or {}).get("source") or {}).get("display_name"),
                authors=[v["author"]["display_name"] for v in r.get("authorships",[])[:4]])
    def cr():
        for r in get("https://api.crossref.org/works",**{"query.title":name+" "+topic,"rows":25,
                "select":"title,DOI,author,published,container-title"})["message"]["items"]:
            yield dict(title=clean((r.get("title") or [""])[0]),year=r.get("published",{}).get("date-parts",[[None]])[0][0],
                doi="https://doi.org/"+r["DOI"],source="https://api.crossref.org/works/"+r["DOI"],
                journal=(r.get("container-title") or [None])[0],
                authors=[" ".join(a.get(k,"") for k in ("given","family","name")).strip() for a in r.get("author",[])[:4]])
    results,errors=parallel(dict(OpenAlex=lambda:list(oa()),Crossref=lambda:list(cr())))
    hits={}
    for rows in results.values():
        for r in rows:
            title=r["title"]
            if not re.search(r"(?<!\w)"+re.escape(name)+r"(?!\w)",title,re.I):continue
            if topic and not any(w.lower() in title.lower() for w in topic.split()):continue
            if re.match(r"^(retraction|retracted|withdrawn)\b",title,re.I):continue
            hits.setdefault((r["doi"] or title).lower(),r)
    return dict(title_matches=list(hits.values())[:limit],errors=errors,checked=list(results))

def lookup(name,include=("photos","papers"),limit=5,country="",kingdom="",topic=""):
    t=resolve(name,kingdom)
    if t["status"]!="resolved":return t
    tasks={}
    if "photos" in include and t["rank"] in ("SPECIES","SUBSPECIES","VARIETY","FORM"):
        tasks["photos"]=lambda:photos(t,limit,country)
    elif "photos" in include:t["photo_note"]="Supply a species or infraspecific name."
    if "papers" in include:
        tasks["papers"]=lambda:bibliography(t["canonicalName"],topic,limit)
        if t["relation"]!="ACCEPTED" and name.lower()!=t["canonicalName"].lower():
            tasks["original_name_papers"]=lambda:bibliography(t["matched_name"],topic,limit)
    data,errors=parallel(tasks)
    return dict(taxon=t,**data,errors=errors)

def wiki(q,lang):
    raw=get(f"https://{lang}.wikipedia.org/w/api.php",action="query",generator="search",gsrsearch=q,gsrlimit=6,
        prop="pageprops|extracts",exintro=1,explaintext=1,exchars=610,exlimit=6,format="json",formatversion=2)
    if not raw.get("query",{}).get("pages") and len(q.split())>3:
        return wiki(" ".join(q.split()[:3]),lang)
    return [dict(title=x["title"],extract=x.get("extract",""),url=f"https://{lang}.wikipedia.org/?curid="+str(x["pageid"]))
        for x in sorted(raw.get("query",{}).get("pages",[]),key=lambda a:a["index"])]

def identify(traits="",image_path="",candidates=(),country="",english_keywords="",limit=5,genus_group=""):
    if not (traits or image_path or candidates):raise ValueError("Provide traits, image_path or candidates")
    result={"warning":"仅为候选。优先查 ensemble 多视图排序、模型分歧和覆盖提示，不要将分数视为正确率。核对地理、虫态、鉴别特征和近似种，证据不足时停在属或科。"}
    names=list(candidates)
    if image_path:
        from vision import predict
        inat=predict(image_path,10)
        result["local_model"]=inat[:limit]
        try:
            from ensemble import rank_image
            ranked=rank_image(image_path,max(10,limit),inat=inat,genus_group=genus_group)
            result["ensemble"]=ranked
            names.extend(x["name"] for x in ranked["ranked"][:2])
            names.extend(x["name"] for x in ranked["review_candidates"][:3])
        except Exception as e:
            result["ensemble_error"]=type(e).__name__+": "+str(e)[:150]
        try:
            from broad import classify
            broad=classify(image_path,10)
            result['broad_model']={**broad,'top':broad['top'][:limit],'orders':broad['orders'][:limit]}
            direct=[x['name'] for x in result['broad_model']['top'] if x['name']]
            if direct:names.append(direct[0])
            try:
                from collections import Counter
                from gallery import gallery
                near=gallery('search',image_path=image_path,limit=5)['matches']
                votes=Counter(r.get('order') or r.get('group') for r in near if r.get('order') or r.get('group'))
                checks=[]
                for taxon,n in votes.most_common():
                    if n<2:continue
                    ranks=[i for i,x in enumerate(broad['top'],1) if taxon in (x['order'],x['class'],x['phylum'],x['family'])]
                    checks.append(dict(taxon=taxon,neighbors=n,first_label_rank_in_top10=min(ranks,default=None),
                        conflict_with_first_label=1 not in ranks))
                    if n>=3:names.append(taxon)
                result['review']=dict(repeated_groups=checks,note='近邻以库内类群标记分组，仅提示需要核查的方向。冲突时保留两路结果；未进前十不表示可以排除。')
            except Exception as e:
                result['review_error']=str(e)[:150]
            names.extend(x['order'] for x in result['broad_model']['orders'][:2])
            names.extend(direct[1:2])
        except Exception as e:
            result['broad_error']=type(e).__name__+': '+str(e)[:150]
        names.extend(x["name"] for x in result["local_model"])
    searches={}
    if traits:
        lang="zh" if re.search("[一-鿿]",traits) else "en"
        searches["traits"]=lambda:wiki(traits,lang)
    if english_keywords: searches["english"]=lambda:wiki(english_keywords,"en")
    pages,errors=parallel(searches)
    result.update(leads=pages,errors=errors)
    from review import field_notes
    result['field_notes']=field_notes(names+[traits,english_keywords])
    for group in sorted(pages.values(),key=lambda x:0 if x is pages.get("english") else 1):
        for p in group:
            text=p["extract"]
            match=re.search(r"(?:[（(]|[学學]名[：:]\s*|^(?!The |An |This |These |Common ))([A-Z][a-z]{2,} [a-z]{3,})(?=[，,）) .]|$)",text)
            if match:names.append(match[1])
    def check(n):
        t=resolve(n)
        if t["status"]=="resolved" and country:
            try:t["regional_records"]=get(GB+"occurrence/search",taxonKey=t["key"],country=country.upper(),limit=0)["count"]
            except Exception:t["regional_records"]=None
        return t
    checks,failed=parallel({n:lambda n=n:check(n) for n in list(dict.fromkeys(names))[:5]})
    errors.update(failed)
    result["name_checks"]=list(checks.values())
    return result
