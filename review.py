"""Review queues preserve raw vision ranks. No image IDs or user labels here."""
from collections import defaultdict, Counter
from statistics import median
from itertools import combinations


def summarize(hits, requested=()):
    """Aggregate unique occurrences before truncation. Counts do not indicate truth."""
    by_name = defaultdict(dict)
    for name in requested:
        by_name[name]
    for h in hits:
        key = h.get('source') or h.get('link') or h.get('path')
        if key:
            by_name[h['name']].setdefault(key, h)
    rows = []
    for name, records in by_name.items():
        scores = sorted(h['cosine'] for h in records.values())
        rows.append(dict(name=name, n=len(scores), median=round(median(scores),5) if scores else None,
                         best=max(scores,default=None), sparse=len(scores)<3,
                         basis=dict(Counter(h.get('basis') or 'unspecified' for h in records.values()))))
    return sorted(rows,key=lambda r: -(r['median'] if r['n'] else -2))


def review_queue(lists, ranked, stats, refs, coverage):
    """Rescue cross-model leads and unlabelled genera with family-level support."""
    shown = {r['name'] for r in ranked[:5]}
    order = ranked[0]['order']
    model_ranks = defaultdict(dict)
    family_ranks = {}
    for model, entries in lists.items():
        for pos, item in enumerate(entries[:30],1):
            if item['order'] != order:
                continue
            family = item['family']
            family_ranks[family] = min(pos,family_ranks.get(family,31))
            if pos <= 20:
                model_ranks[item['name']][model] = pos
    # Prefer the closest available reference within each fallback genus.
    genus_stats={}
    for taxon,data in stats.items():
        g=taxon.split()[0]
        if data.get('median') is not None and data['median']>genus_stats.get(g,{}).get('median',-2):
            genus_stats[g]=dict(data,reference_taxon=taxon)
    missing = []
    seen = set()
    for ref in refs:
        family = ref.get('family')
        genus = ref['name'].split()[0]
        if ref.get('order') != order or family not in family_ranks or genus in seen:
            continue
        if any(groups.get(genus,0) for groups in coverage) or not coverage:
            continue
        seen.add(genus)
        missing.append(dict(name=genus, family=family, rank='genus',
                            gallery=genus_stats.get(genus,{}), family_best_rank=family_ranks[family], reason='同科进入前30，属无模型标签，须回查图版'))
    missing.sort(key=lambda x:(x['family_best_rank'],-x['gallery'].get('median',-2)))
    cross = []
    for name, ranks in model_ranks.items():
        if len(ranks)<2 or name in shown:
            continue
        gallery = stats.get(name,{})
        cross.append(dict(name=name, model_ranks=ranks, gallery=gallery,
                          reason='两模型均进入前20，融合前五未显示'))
    cross.sort(key=lambda r:(not (r['gallery'].get('n',0)>=3 and r['gallery']['median']>=.60),sum(r['model_ranks'].values())))
    return missing[:4]+cross[:6]


def pairwise(cells, observed, context, names):
    pairs=[]
    for a,b in combinations(dict.fromkeys(names),2):
        shared=[]; pending=[]; supports=[]; unresolved=[]
        left,right=cells.get(a,{}),cells.get(b,{})
        for c in sorted(set(left)|set(right)):
            def single(row):
                entries=row.get(c,[])
                states={v['state'].strip().casefold() for v in entries}
                if len(states)==1 and any(v['verified_quote'] for v in entries):
                    return next(iter(states))
            x,y=single(left),single(right)
            if not context or context.strip().casefold() in ('未知','unknown','不明') or not x or not y:
                unresolved.append(c)
            elif x==y:
                shared.append(c)
            elif c not in observed or observed[c].casefold() not in (x,y):
                pending.append(c)
            else:
                supports.append(dict(character=c,favors=a if observed[c].casefold()==x else b))
        pairs.append(dict(names=[a,b],shared=shared,needed=pending,incomplete=unresolved,
                          contrasts=supports,retain_both=len({s['favors'] for s in supports})!=1))
    return pairs


GUIDES = {
 'Hypochilidae': dict(check='同时比较 Ectatosticta 与 Hypochilus。补拍整网与附着基底、眼区、腹面书肺区，核实野外产地。斑纹长足不足以排除其他科。',
                     source='https://doi.org/10.3897/zookeys.954.52254', location='Introduction, Fig. 7'),
 'Ephebopus': dict(check='与其他有浅色膝纹的捕鸟蛛并查。E. rufescens 成雌核对窄平行纵纹、腿膝关节黄带及受精囊，成雄看触肢球和插入器。不可仅凭暖色纵纹定种。',
                   source='https://www.researchgate.net/publication/277709329',location='West et al. 2008, E. rufescens, Diagnosis, figs. 7–8, 17–18'),
 'Phrixotrichus': dict(check='成对腹背斑不能区分 P. scrofa 与 P. vulpinus。按性别核对受精囊、雄性触肢器，并检查来源地。另比较 Bistriopelma。',
                       source='https://www.scielo.cl/scielo.php?pid=S0718-89942024000200329&script=sci_arttext',location='Phrixotrichus, figs. 3, 4, 12, 15')
}


def field_notes(names):
    tokens={t for name in names for t in name.split()}
    if tokens.intersection({'Ectatosticta','Hypochilus'}):
        tokens.add('Hypochilidae')
    return {k:v for k,v in GUIDES.items() if k in tokens}
