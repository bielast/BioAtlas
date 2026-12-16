"""Federated taxonomic sources. Matching records are independent evidence, not votes."""
import re,requests,xml.etree.ElementTree as ET
from urllib.parse import quote
from bio import get,GB,UA,pick,parallel,resolve
CHECKS={'spiders':'80dd9c94-241b-4d49-999f-c89de7648525','afrobees':'da38f103-4410-43d1-b716-ea6b1b92bbac','fauna_europaea':'90d9e8a6-0ce1-472d-b682-3451095dbc5a','belgian_lepidoptera':'848271aa-6a4f-4bae-a055-7081f3e70c4b','wcvp':'f382f0ce-323a-4091-bb9f-add557f3a9a2','col_china_2022':'3ee6fce9-9056-48f5-96fb-a2339bdb947e'}
GROUPS={'general':['gbif','col','itis','inat','ncbi','uniprot','wikidata'],'insects':['gbif','col','inat','specimens','plazi','fauna_europaea','col_china_2022','epmc'],'plant':['gbif','col','ipni','wfo','wcvp','specimens'],'marine':['worms','obis','gbif','col','inat'],'fungi':['fungorum','gbif','col','ncbi','inat'],'literature':['epmc','pubmed','plazi','pmc'],'collections':['specimens','types','checklists']}
from museums import DIRECT,direct
GROUPS['museums']=list(DIRECT)+['specimens','types']
SOURCES=sorted(set(sum(GROUPS.values(),[]))|set(CHECKS)|{'pbdb','globi'})
def fetch(k,n,limit):
    esc=quote(n,safe='')
    def same(v):return str(v).casefold()==n.casefold()
    def exact(rows,field,fields,url):
        return [dict(**pick(x,fields),link=url(x)) for x in rows if x and same(x.get(field))][:limit]
    if k in DIRECT:return direct(k,n,limit)
    if k=='gbif':return [resolve(n)]
    if k=='col':
        rows=get('https://api.checklistbank.org/dataset/3LR/nameusage/search',q=n,limit=12)['result']
        return [dict(label=r['usage']['label'],status=r['usage']['status'],link='https://www.catalogueoflife.org/data/taxon/'+r['id'],sector=r.get('sectorDatasetKey')) for r in rows if same(r['usage']['name']['scientificName'])][:limit]
    if k=='itis':
        return exact(get('https://www.itis.gov/ITISWebService/jsonservice/searchByScientificName',srchKey=n)['scientificNames'],'combinedName','combinedName tsn author kingdom',lambda x:'https://www.itis.gov/servlet/SingleRpt/SingleRpt?search_topic=TSN&search_value='+x['tsn'])
    if k=='inat':
        return exact(get('https://api.inaturalist.org/v1/taxa',q=n,per_page=10)['results'],'name','name rank is_active preferred_common_name observations_count',lambda x:f"https://www.inaturalist.org/taxa/{x['id']}")
    if k=='ipni':
        return exact(get('https://www.ipni.org/api/1/search',q=n)['results'],'name','name authors rank family publication publicationYear',lambda x:'https://www.ipni.org'+x['url'])
    if k=='wfo':
        d=get('https://list.worldfloraonline.org/matching_rest.php',input_string=n)
        x=d.get('match')
        return [dict(**pick(x,'wfo_id full_name_plain placement'),link='https://www.worldfloraonline.org/taxon/'+x['wfo_id'])] if x and same(d['parsedName']['canonical_form']) else []
    if k=='worms':
        url='https://www.marinespecies.org/rest/AphiaRecordsByName/'+esc
        r=requests.get(url,params=dict(like='false',marine_only='false'),timeout=(4,10),headers={'User-Agent':UA})
        r.raise_for_status()
        return [] if r.status_code==204 else exact(r.json(),'scientificname','AphiaID scientificname authority status valid_name rank',lambda x:x['url'])
    if k=='obis':
        return exact(get('https://api.obis.org/v3/taxon/complete/'+esc),'scientificName','scientificName scientificNameAuthorship family rank acceptedNameUsageID',lambda x:f"https://obis.org/taxon/{x['id']}")
    if k=='uniprot':
        return exact(get('https://rest.uniprot.org/taxonomy/search',query=f'scientific:"{n}"',format='json',size=5)['results'],'scientificName','scientificName rank commonName taxonId active',lambda x:f"https://www.uniprot.org/taxonomy/{x['taxonId']}")
    if k=='wikidata':
        return exact(get('https://www.wikidata.org/w/api.php',action='wbsearchentities',search=n,language='en',format='json')['search'],'label','label description id',lambda x:'https://www.wikidata.org/wiki/'+x['id'])
    if k in ('ncbi','pmc','pubmed'):
        db='taxonomy' if k=='ncbi' else k
        term=n+'[Scientific Name]' if k=='ncbi' else f'"{n}"[Title/Abstract]'+(' AND open access[filter]' if k=='pmc' else '')
        ids=get('https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi',db=db,term=term,retmode='json',retmax=limit)['esearchresult']['idlist']
        base={'ncbi':'https://www.ncbi.nlm.nih.gov/Taxonomy/Browser/wwwtax.cgi?id=','pmc':'https://pmc.ncbi.nlm.nih.gov/articles/PMC','pubmed':'https://pubmed.ncbi.nlm.nih.gov/'}[k]
        return [dict(id=('PMC' if k=='pmc' else '')+i,link=base+i,query=term) for i in ids]
    if k=='epmc':
        d=get('https://www.ebi.ac.uk/europepmc/webservices/rest/search',query=f'TITLE_ABS:"{n}"',format='json',pageSize=limit)
        return [dict(**pick(x,'title authorString pubYear doi pmcid isOpenAccess'),link=f"https://europepmc.org/article/{x['source']}/{x['id']}") for x in d['resultList']['result']]
    if k=='pbdb':
        return exact(get('https://paleobiodb.org/data1.2/taxa/single.json',name=n,show='attr').get('records',[]),'nam','oid nam att par noc',lambda x:'https://paleobiodb.org/classic/basicTaxonInfo?taxon_no='+x['oid'].split(':')[-1])
    if k=='fungorum':
        r=requests.get('https://www.indexfungorum.org/ixfwebservice/fungus.asmx/NameSearch',params=dict(SearchText=n,AnywhereInText='false',MaxNumber=10),headers={'User-Agent':UA},timeout=(4,10))
        r.raise_for_status()
        rows=[{c.tag.replace('_x0020_','_'):c.text for c in e} for e in ET.fromstring(r.content)]
        return exact(rows,'NAME_OF_FUNGUS','NAME_OF_FUNGUS AUTHORS YEAR_OF_PUBLICATION RECORD_NUMBER',lambda x:'https://www.indexfungorum.org/Names/NamesRecord.asp?RecordID='+x['RECORD_NUMBER'])
    if k in CHECKS or k=='checklists':
        ds={'datasetKey':CHECKS[k]} if k in CHECKS else {}
        rows=get(GB+'species/search',q=n,limit=15 if ds else 100,**ds)['results']
        hits=[];seen=set()
        for x in rows:
            key=x['datasetKey']
            if not same(x.get('canonicalName')) or key in seen or (ds and key!=CHECKS[k]):continue
            seen.add(key)
            hits.append(dict(**pick(x,'scientificName rank taxonomicStatus family taxonID'),dataset='https://www.gbif.org/dataset/'+key,link='https://www.gbif.org/species/'+str(x['key'])))
            if len(hits)>=limit:break
        if hits and not ds:
            names,_=parallel({x['dataset']:lambda x=x:get(GB+'dataset/'+x['dataset'].split('/')[-1])['title'] for x in hits})
            for x in hits:x['checklist']=names.get(x['dataset'])
        return hits
    if k in ('specimens','types'):
        params={'basisOfRecord':'PRESERVED_SPECIMEN'}
        if k=='specimens':params['mediaType']='StillImage'
        else:params['typeStatus']=['Holotype','Lectotype','Neotype','Syntype','Paratype','Isotype']
        rows=get(GB+'occurrence/search',scientificName=n,limit=20,**params)['results']
        out=[]
        for x in rows:
            if not (same(x.get('species')) or same(x.get('genus'))) or (k=='types' and not x.get('typeStatus')):continue
            m=next((z for z in x.get('media',[]) if z.get('type')=='StillImage'),{})
            out.append(dict(**pick(x,'scientificName institutionCode collectionCode catalogNumber typeStatus identifiedBy country'),media=pick(m,'identifier creator license'),link='https://www.gbif.org/occurrence/'+str(x['key'])))
        return out[:limit]
    if k=='plazi':
        result=[]
        for x in get(GB+'species/search',q=n,limit=100)['results']:
            uid=x.get('taxonID','').split('.')[0]
            if not same(x.get('canonicalName')) or not re.fullmatch('[a-fA-F0-9]{32}',uid):continue
            ds=get(GB+'dataset/'+x['datasetKey'])
            if ds.get('publishingOrganizationKey')!='7ce8aef0-9e92-11dc-8738-b8a03c50a862':continue
            result.append(dict(name=x['scientificName'],title=ds['title'],doi=ds.get('doi'),link='https://treatment.plazi.org/id/'+uid,dataset='https://www.gbif.org/dataset/'+x['datasetKey']))
            if len(result)>=limit:break
        return result
    if k=='globi':
        url='https://api.globalbioticinteractions.org/interaction'
        d=get(url,sourceTaxon=n,limit=limit,fields='source_taxon_name,interaction_type,target_taxon_name,reference_citation,reference_doi')
        return [dict(zip(d['columns'],v)) for v in d['data'] if same(v[0])][:limit]
    raise ValueError('Unknown source')

def databases(name,group='general',sources=None,limit=3):
    name=' '.join(name.split())
    if not re.fullmatch(r'[A-Za-zÀ-ž×][-A-Za-zÀ-ž×. ]{1,119}',name):raise ValueError('Canonical scientific name required')
    keys=sources or GROUPS[group]
    data,errors=parallel({k:lambda k=k:fetch(k,name,limit) for k in keys})
    return dict(query=name,records=data,errors=errors,empty=[k for k,v in data.items() if not v],
        caution='未命中不代表不存在。GBIF 转接的名录有版本差异且可能与直接来源重叠。命名记录、互作、标本和文献不是接受名投票。')
