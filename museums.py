"""Public museum records. Local catalogue, collection-specific GBIF, and direct portals."""
import json,re
from functools import lru_cache
from pathlib import Path
from bio import get,GB,pick,resolve

ROOT=Path(__file__).resolve().parent
DIRECT=('nhm_london','naturalis','ala')
NHM='05ff2255-c38a-40c9-b657-4ccb55ab2feb'


def local_preview(row):
    k=str(row.get('catalog') or '')
    if not k.isdigit() or row.get('source')!='https://www.gbif.org/occurrence/'+k:
        return {}
    p=ROOT/'museum13-images'/(k+'.jpg')
    if not p.is_file():return {}
    return {'local_image':str(p)}


def unique_taxa(rows,limit):
    first={};other=[];seen=set()
    for row in rows:
        key=row.get('link')
        if key in seen:continue
        seen.add(key)
        if row['name'] in first:other.append(row)
        else:first[row['name']]=row
    return (sorted(first.values(),key=lambda r:' ' not in r['name'])+other)[:limit]


def direct(provider,name,limit):
    """Return only records matching the requested taxon and preserved-specimen basis."""
    parts=name.split()
    if not re.fullmatch('[A-Za-z]+(?: [A-Za-z-]+)?',name):
        raise ValueError('Use a canonical genus or binomial')
    genus=parts[0]
    def accept(g,s):
        return (g or '').casefold()==genus.casefold() and (len(parts)==1 or (s or '').casefold()==name.casefold())
    hits=[]
    if provider=='nhm_london':
        filters={'genus':genus}
        if len(parts)==2:filters['specificEpithet']=parts[1]
        payload=get('https://data.nhm.ac.uk/api/3/action/datastore_search',
                    resource_id=NHM,filters=json.dumps(filters,separators=(',',':')),limit=30)
        for x in payload['result']['records']:
            g=x.get('genus');s=((g or '')+' '+(x.get('specificEpithet') or '')).strip()
            if x.get('basisOfRecord')!='PreservedSpecimen' or not accept(g,s):continue
            media=next((m for m in x.get('associatedMedia') or [] if isinstance(m,dict)
                        and m.get('type')=='StillImage' and m.get('category')=='Specimen'),{})
            hits.append(dict(name=s,institution=x.get('institutionCode'),catalog=x.get('catalogNumber'),
                        media=pick(media,'identifier license rightsHolder'),type_status=x.get('typeStatus'),
                        link='https://data.nhm.ac.uk/object/'+x['occurrenceID']))
    elif provider=='naturalis':
        key='identifications.scientificName.'+('fullScientificName' if len(parts)==2 else 'genusOrMonomial')
        resp=get('https://api.biodiversitydata.nl/v2/specimen/query',**{key:name,'_size':25})
        for row in resp['resultSet']:
            x=row['item']
            if x.get('recordBasis')!='PreservedSpecimen' or x.get('objectPublic') is False:continue
            for det in x.get('identifications',[]):
                if not det.get('preferred'):continue
                n=det.get('scientificName',{});g=n.get('genusOrMonomial');s=n.get('fullScientificName')
                if not accept(g,s):continue
                link=x.get('unitGUID')
                if not link:continue
                hits.append(dict(name=s or g,institution=x.get('sourceInstitutionID'),catalog=x.get('unitID'),
                                 stage=x.get('phaseOrStage'),record_license=x.get('license'),link=link))
                break
    elif provider=='ala':
        q=('genus:' if len(parts)==1 else 'species:')+'"'+name+'"'
        d=get('https://biocache-ws.ala.org.au/ws/occurrences/search',q=q,
              fq=['basis_of_record:PRESERVED_SPECIMEN','multimedia:Image'],pageSize=30)
        for x in d['occurrences']:
            if x.get('basisOfRecord')!='PRESERVED_SPECIMEN' or not accept(x.get('genus'),x.get('species')):continue
            hits.append(dict(name=x.get('species') or x['genus'],institution=x.get('institutionName'),
                         catalog=x.get('raw_catalogNumber'),dataset=x.get('dataResourceName'),
                         image=x.get('imageUrl'),record_license=x.get('license'),
                         link='https://biocache.ala.org.au/occurrences/'+x['uuid']))
    else:raise ValueError('Unknown provider')
    hits.sort(key=lambda r:not bool(r.get('media') or r.get('image')))
    return unique_taxa(hits,limit)


@lru_cache(1)
def catalog():
    return json.loads((ROOT/'collections13.json').read_text('utf8'))


def museums(action='catalog',name='',dataset='',query='',limit=10,offset=0):
    if action=='catalog':
        pattern=query.strip().casefold()
        rows=[r for r in catalog() if (not dataset or dataset==r['key']) and
              pattern in ' '.join([r['title'],r.get('publisher') or '',*r['institutions']]).casefold()]
    elif action=='local':
        from gallery import references,eligible
        rows=[r for r in references()[0] if r.get('basis')=='PRESERVED_SPECIMEN' and
              (not dataset or r.get('dataset')==dataset) and eligible(r,name) and
              (not query or query.casefold() in (r.get('institution') or '').casefold())]
        rows=unique_taxa([dict(link=r['source'],**pick(r,'name institution accession catalog type_status source credit license image_url dataset')) for r in rows],len(rows))
        for row in rows[offset:offset+limit]:row.update(local_preview(row))
    elif action=='live':
        if not re.fullmatch('[a-fA-F0-9]{8}(?:-[a-fA-F0-9]{4}){3}-[a-fA-F0-9]{12}',dataset):
            raise ValueError('Specify one GBIF dataset UUID from catalog')
        if not re.fullmatch('[A-Za-z]+(?: [A-Za-z-]+)?',name):
            raise ValueError('Specify a genus or binomial')
        t=None
        # The local catalogue disambiguates accepted genera from names ending in 'spec'.
        if ' ' not in name:
            from genus_index import catalog as labels
            taxa,groups,_=labels()
            matches=[taxa[i] for i in groups.get(name.casefold(),()) if taxa[i]['name'].casefold()==name.casefold()]
            if len(matches)==1:t=dict(key=matches[0]['key'],rank='GENUS')
        if not t:t=resolve(name,'Animalia')
        if t.get('rank') not in ('GENUS','SPECIES'):return dict(unresolved=t)
        res=get(GB+'occurrence/search',datasetKey=dataset,taxonKey=t['key'],basisOfRecord='PRESERVED_SPECIMEN',
                mediaType='StillImage',limit=50,offset=offset)
        rows=[]
        for x in res['results']:
            if x.get('datasetKey')!=dataset or x.get('basisOfRecord')!='PRESERVED_SPECIMEN' or x.get('occurrenceStatus')=='ABSENT':continue
            if x.get('speciesKey' if t['rank']=='SPECIES' else 'genusKey')!=t['key']:continue
            m=next((m for m in x.get('media',[]) if m.get('type')=='StillImage' and m.get('identifier')),None)
            if m:
                rows.append(dict(name=x.get('species') or x['genus'],institution=x.get('institutionCode'),
                    catalog=x.get('catalogNumber'),type_status=x.get('typeStatus'),dataset=dataset,
                    media=pick(m,'identifier creator rightsHolder license'),link='https://www.gbif.org/occurrence/'+str(x['key'])))
        return dict(records=unique_taxa(rows,limit),examined=len(res['results']),
                    next_offset=None if res.get('endOfRecords') else offset+50,
                    note='每页从最多50条原始记录中优先展示不同种。请查验单张照片许可及鉴定。')
    else:raise ValueError('Unknown action')
    return dict(total=len(rows),records=rows[offset:offset+limit],
                next_offset=offset+limit if offset+limit<len(rows) else None,
                note='目录按 GBIF 数据集列出。同一机构可发布多份数据集。local 只检索随附馆藏。')
