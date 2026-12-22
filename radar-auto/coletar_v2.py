"""Coleta matérias completas, com data, URL original e fonte editorial identificada."""
import concurrent.futures as cf
import datetime as dt
import json
import re
from pathlib import Path
from urllib.parse import urljoin,urlsplit
from zoneinfo import ZoneInfo

import feedparser
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
import trafilatura
from bs4 import BeautifulSoup
from qa_v2 import TITLES,norm,tokens,direct_url
from coletar import weather

TZ=ZoneInfo("America/Sao_Paulo")
NOW=dt.datetime.now(TZ)
DAY=NOW.date()
ROOT=Path("radar-auto/output")
ROOT.mkdir(parents=True,exist_ok=True)
UA={"User-Agent":"RadarDiario/2.0 (+leitura pessoal de fontes jornalisticas publicas)"}
EBC="https://agenciabrasil.ebc.com.br"
LOCAL=[
 ("Agência Brasil","https://agenciabrasil.ebc.com.br/ultimas",r"/(?:internacional|politica|economia|geral|justica|saude|esportes|cultura|meio-ambiente|educacao)/noticia/\d{4}-\d{2}/"),
 ("Agência Brasil","https://agenciabrasil.ebc.com.br/internacional",r"/internacional/noticia/\d{4}-\d{2}/"),
 ("Agência Brasil","https://agenciabrasil.ebc.com.br/politica",r"/politica/noticia/\d{4}-\d{2}/"),
 ("Agência Brasil","https://agenciabrasil.ebc.com.br/economia",r"/economia/noticia/\d{4}-\d{2}/"),
 ("Agência Brasil","https://agenciabrasil.ebc.com.br/esportes",r"/esportes/noticia/\d{4}-\d{2}/"),
 ("Agência Brasil","https://agenciabrasil.ebc.com.br/saude",r"/saude/noticia/\d{4}-\d{2}/"),
 ("Agência Brasil","https://agenciabrasil.ebc.com.br/cultura",r"/cultura/noticia/\d{4}-\d{2}/"),
 ("Prefeitura de Pelotas","https://www.pelotas.rs.gov.br/listar-noticias",r"/noticia/[^/]+"),
 ("A Hora do Sul","https://ahoradosul.com.br/",r"/conteudos/\d{4}/\d{2}/\d{2}/"),
 ("UFPel","https://ccs2.ufpel.edu.br/wp/",r"/wp/\d{4}/\d{2}/\d{2}/"),
 ("Arte-se","https://portalarte-se.com/",r"/[a-z0-9-]{15,}/?$"),
 ("Prefeitura de Porto Alegre","https://www.prefeitura.poa.br/smc",r"/[a-z0-9-]+/noticias/[^/]+"),
 ("Secretaria da Cultura do RS","https://cultura.rs.gov.br/noticias",r"^/[a-z0-9-]{20,}/?$"),
 ("Prefeitura de Pelotas","https://www.pelotas.rs.gov.br/index.php/listar-noticias/2026",r"/noticia/[^/]+"),
 ("CNN Brasil","https://www.cnnbrasil.com.br/economia/",r"/economia/.+"),
 ("Exame","https://exame.com/inteligencia-artificial/",r"/inteligencia-artificial/[^/]+"),
 ("Exame","https://exame.com/carreira/",r"/carreira/[^/]+"),
 ("Canaltech","https://canaltech.com.br/mercado/",r"/mercado/[^/]+"),
 ("G1","https://g1.globo.com/trabalho-e-carreira/",r"/trabalho-e-carreira/noticia/"),
 ("UOL Tilt","https://www.uol.com.br/tilt/",r"/tilt/.+/\d{4}/\d{2}/\d{2}/"),
]
FEEDS=[
 ("Agência Brasil",EBC+"/feed/ultimasnoticias/feed.xml"),
 ("Agência Brasil",EBC+"/rss/ultimasnoticias/feed.xml"),
 ("Agência Brasil",EBC+"/rss/internacional/feed.xml"),
 ("Agência Brasil",EBC+"/rss/politica/feed.xml"),
 ("Agência Brasil",EBC+"/rss/economia/feed.xml"),
 ("Agência Brasil",EBC+"/rss/esportes/feed.xml"),
 ("Agência Brasil",EBC+"/rss/saude/feed.xml"),
 ("Agência Brasil",EBC+"/rss/cultura/feed.xml"),
 ("G1","https://g1.globo.com/rss/g1/"),
 ("G1","https://g1.globo.com/rss/g1/mundo/"),
 ("G1","https://g1.globo.com/rss/g1/politica/"),
 ("G1","https://g1.globo.com/rss/g1/economia/"),
 ("G1","https://g1.globo.com/rss/g1/ciencia-e-saude/"),
 ("Olhar Digital","https://olhardigital.com.br/feed/"),
 ("Canaltech","https://canaltech.com.br/rss/"),
 ("Tecnoblog","https://tecnoblog.net/feed/"),
 ("A Hora do Sul","https://ahoradosul.com.br/feed/"),
 ("UFPel","https://ccs2.ufpel.edu.br/wp/feed/"),
 ("Arte-se","https://portalarte-se.com/feed/"),
 ("Exame","https://exame.com/feed/"),
 ("ge","https://ge.globo.com/rss/ge/"),
 ("ge","https://ge.globo.com/rss/ge/futebol/times/internacional/"),
]
# As editorias usam termos de pauta, nao nomes genericos de empresas/empregos.
RULES=[
 (3,("internacional","mundo","gaza","ucrania","estados unidos","uniao europeia","onu","eleicao","brasil"),("agenciabrasil","g1.globo")),
 (3,("governo","congresso","senado","camara","stf","lula","ministro","eleicoes","politica"),("agenciabrasil","g1.globo")),
 (3,("inflacao","juros","dolar","bolsa","economia","ibge","banco central","investimentos","mercado","pib","credito"),("agenciabrasil","g1.globo")),
 (4,("inteligencia artificial","chatgpt","openai","anthropic","google","microsoft","software","ciberseguranca","tecnologia"," ia "),("olhardigital","canaltech","tecnoblog")),
 (2,("mercado de trabalho","emprego","profissionais","demissoes","contratacoes","desenvolvedores","qualifica","trabalho","carreira","programacao","trabalhadores","talentos","tarefas","vagas"),("olhardigital","canaltech","tecnoblog","agenciabrasil","g1.globo","cnnbrasil","exame.com","itforum","uol.com.br")),
 (3,("pelotas","laranjal","ufpel","rio grande","cangucu","sao lourenco do sul","capao do leao","arroio grande"),("pelotas.","ahoradosul","ufpel")),
 (3,("saude","ciencia","pesquisa","estudo","vacina","anvisa","sus","doenca","cientistas","medicina"),("agenciabrasil","g1.globo","olhardigital","canaltech","ufpel")),
 (0,(),()),
 (2,("cultura","cinema","musica","teatro","espetaculo","exposicao","festival","show","concerto","literatura","recital","rock","metal","programacao","feira","bazar","oficina"),("portalarte-se","pelotas.","ahoradosul","agenciabrasil","g1.globo","prefeitura.poa.br","cultura.rs.gov.br","ufpel")),
 (3,("internacional","colorado","inter","futebol","volei","esporte","campeonato","tenis","copa"),("ge.globo","agenciabrasil","ahoradosul")),
 (2,("inscricoes","prazo","edital","selecao","servico","atendimento","matricula","concurso","vacinacao","cadastro","horario","funcionamento","resultado","cronograma","licita","abertura","programa","recesso"),("pelotas.","ahoradosul","ufpel","prefeitura.poa.br","cultura.rs.gov.br")),
 (1,("astronomia","espaco","planeta","descoberta","historia","arqueologia","cientistas","pesquisa","natureza","museu"),("olhardigital","canaltech","agenciabrasil","g1.globo")),
]
# Fontes diretas primeiro. Não coletar redes sociais, comentários ou posts patrocinados.
def fetch(url,limit=4000000):
    with requests.Session() as session:
        retry=Retry(total=1,backoff_factor=0.5,status_forcelist=(500,502,503,504),
                    respect_retry_after_header=False,raise_on_status=False)
        session.mount("https://",HTTPAdapter(max_retries=retry))
        with session.get(url,headers=UA,timeout=(7,15),stream=True) as response:
            response.raise_for_status()
            data=bytearray()
            for chunk in response.iter_content(65536):
                data.extend(chunk)
                if len(data)>limit:
                    raise ValueError("pagina muito grande")
            return bytes(data),response.url

def host(url):
    return (urlsplit(url).hostname or "").lower()

def date_ok(day):
    try: return 0<=(DAY-dt.date.fromisoformat(str(day)[:10])).days<=2
    except (TypeError,ValueError): return False

def feed_candidates(spec):
    name,url=spec
    try:
        raw,_=fetch(url)
        d=feedparser.parse(raw)
        out=[]
        for e in d.entries[:45]:
            u=e.get("link","")
            title=e.get("title","")
            date=e.get("published_parsed")
            published=dt.datetime(*date[:6],tzinfo=dt.timezone.utc) if date else None
            if published and not dt.timedelta(0)<=NOW-published<=dt.timedelta(hours=48):continue
            stamp=published.astimezone(TZ).date().isoformat() if published else None
            if stamp and not date_ok(stamp): continue
            if direct_url(u) and title:
                out.append(dict(url=u,title=title,publisher=name,feed_date=stamp))
        print("FEED",name,url,len(out),flush=True)
        return out
    except Exception as e:
        print("FEED_FALHA",url,type(e).__name__,str(e)[:100],flush=True)
        return []

def page_candidates(spec):
    name,url,pattern=spec
    try:
        data,_=fetch(url)
        doc=BeautifulSoup(data,"html.parser")
        out=[]
        used=set()
        for a in doc.find_all("a",href=True):
            u=urljoin(url,a["href"]).split("#")[0].split("?")[0]
            title=" ".join(a.stripped_strings).strip()
            if host(u).removeprefix("www.")!=host(url).removeprefix("www.") or not re.search(pattern,urlsplit(u).path) or len(title)<20 or u in used: continue
            used.add(u)
            out.append(dict(url=u,title=title,publisher=name,feed_date=None))
            if len(out)>=45:break
        print("PAGINA",name,len(out),flush=True)
        return out
    except Exception as e:
        print("PAGINA_FALHA",name,type(e).__name__,str(e)[:100],flush=True)
        return []

def extract(c):
    try:
        raw,url=fetch(c["url"])
        if not direct_url(url):return None
        # O redirecionamento deve permanecer no mesmo dominio editorial.
        a=host(c["url"]).removeprefix("www.")
        b=host(url).removeprefix("www.")
        if a!=b and not (a.endswith("."+b) or b.endswith("."+a)):return None
        doc=trafilatura.bare_extraction(raw,url=url,with_metadata=True,include_comments=False,include_tables=False,favor_precision=True)
        if doc is None: return None
        d=doc.date or c["feed_date"]
        if not date_ok(d):return None
        body=(doc.text or "").strip()
        title=(doc.title or c["title"]).strip()
        if len(body.split())<65 or len(title)<15:return None
        if re.search(r"\b(publi ?editorial|conteudo patrocinado|oferecimento|publicidade paga|opiniao:)\b",norm(title)):return None
        # Datas de publicação comprovadas e corpo efetivo da reportagem, nunca apenas manchete.
        return dict(url=url.split("#")[0],titulo=title,veiculo=c["publisher"],publicado=str(d)[:10],texto=body[:11000])
    except Exception as e:
        return None

def activity_location(url, title, body=""):
    name=host(url).removeprefix("www.")
    location=norm(title+" "+body[:2000])
    if name.endswith(".pelotas.rs.gov.br") or name=="pelotas.rs.gov.br" or re.search(r"\b(pelotas|laranjal|ufpel)\b",location):
        return 300
    if re.search(r"\b(rio grande|cassino|cangucu|sao lourenco do sul|capao do leao|arroio grande|morro redondo|arroio do padre|pedro osorio|jaguarao|zona sul do rs)\b(?! do sul)",location):
        return 250
    if name=="prefeitura.poa.br" or re.search(r"\bporto alegre\b",location):
        return 200
    if name=="cultura.rs.gov.br" or re.search(r"\b(rio grande do sul|gaucho|gaucha|serra gaucha|rs)\b",location):
        return 100
    return 0

def rock_priority(title):
    return 15 if re.search(r"\b(rock|metal|hardcore|punk)\b",norm(title)) else 0

def score(c,idx):
    count,terms,hosts=RULES[idx]
    h=host(c["url"]); t=" "+norm(c["title"])+" "
    if not count or not any(x in h for x in hosts):return -1
    hits=sum(1 for x in terms if x in t)
    if idx==5 and not any(x in h for x in ("pelotas.","ahoradosul","ufpel")):return -1
    if idx==10:
        civic=("prova de vida","censo","prevpel","edital","inscric","prazo","matricula","concurso","vacinacao","cadastro","atendimento","recesso","servico","funcionamento","licitac","cronograma")
        if not any(x in t for x in civic):return -1
        return 20+hits*4+8*sum(x in t for x in civic)+activity_location(c["url"],c["title"])
    if idx==4 and not any(x in t for x in ("tecnologia"," ti ","software","programacao","desenvolved","inteligencia artificial"," ia ","empresa de tecnologia","digital","ciberseguranca")):return -1
    if idx==4 and re.search(r"\b(vagas|oportunidades) (de emprego )?em\b",t) and "tecnologia" not in t:return -1
    if idx==8:
        if "sertanejo" in t or not hits:return -1
        return hits*4+activity_location(c["url"],c["title"])+rock_priority(t)
    if idx==9 and re.search(r"\binter\b|internacional|colorado",t):return 40+hits
    if idx in (0,1,2,6,8,9) and "agenciabrasil.ebc.com.br" in h:
        section_path={0:"internacional",1:"politica",2:"economia",6:"saude",8:"cultura",9:"esportes"}[idx]
        if "/"+section_path+"/noticia/" in c["url"]:return 15+hits*4-(20 if idx==6 and "papai noel" in t else 0)
    return hits*4 if hits else -1

def duplicate(a,b):
    if a["url"]==b["url"]:return True
    x,y=set(tokens(a["titulo"])),set(tokens(b["titulo"]))
    # Comparacao global, inclusive entre editorias.
    return bool(x and y and len(x&y)/min(len(x),len(y))>=.76)

def previous_articles():
    """Recupera links e títulos auditados de releases recentes do próprio Radar."""
    repo="andlopper/small-space-notes-site"
    previous=[]
    for days in (1,2):
        day=DAY-dt.timedelta(days=days)
        release=f"https://api.github.com/repos/{repo}/releases/tags/radar-{day}"
        try:
            raw,_=fetch(release,200000)
            assets=json.loads(raw).get("assets",[])
            metadata=next((a["browser_download_url"] for a in assets if a["name"]=="metadata.json"),None)
            expected=f"https://github.com/{repo}/releases/download/radar-{day}/metadata.json"
            if metadata!=expected:
                continue
            raw,_=fetch(expected,100000)
            record=json.loads(raw)
            if record.get("date")==str(day):
                previous.extend(a for a in record.get("reviewed_articles",[]) if "url" in a and "titulo" in a)
        except requests.HTTPError as exc:
            if exc.response.status_code!=404:
                print("HISTORICO_EDICAO_INDISPONIVEL",day,exc.response.status_code,flush=True)
        except (requests.RequestException, ValueError, KeyError) as exc:
            print("HISTORICO_EDICAO_FALHA",day,type(exc).__name__,flush=True)
    return previous

def already_announced(article, history):
    if any(article["url"]==old["url"] for old in history):
        return True
    if not any(duplicate(article,old) for old in history):
        return False
    update=r"\b(cancelad[oa]|adiad[oa]|remarcad[oa]|reagendad[oa]|suspens[oa]|novo local|nova data|novo prazo)\b"
    return not re.search(update,norm(article["titulo"]))

def main():
    history=previous_articles()
    events=json.loads(Path(__file__).with_name("eventos-anunciados.json").read_text(encoding="utf-8"))
    candidates=[]
    with cf.ThreadPoolExecutor(max_workers=8) as pool:
        for r in pool.map(feed_candidates,FEEDS):candidates.extend(r)
        for r in pool.map(page_candidates,LOCAL):candidates.extend(r)
    unique={c["url"]:c for c in candidates}
    candidates=list(unique.values())
    ranked={}
    chosen=[]
    used=[]
    # Priorizar editorias específicas antes das genéricas, impedindo repetição.
    for idx in (10,4,5,8,3,9,6,11,2,1,0):
        ranked[idx]=sorted((c for c in candidates if score(c,idx)>=0),key=lambda c:score(c,idx),reverse=True)[:35]
    # Segunda via para mercado de tecnologia: manchetes podem omitir o setor.
    # A elegibilidade final exige os dois temas no texto efetivamente extraído.
    tech_terms=("tecnologia","software","programacao","desenvolved","inteligencia artificial","ciberseguranca"," ti ","digital")
    work_terms=("emprego","contratac","demiss","carreira","profission","trabalh","vagas","talentos","qualifica","salario","estagio")
    def market_candidate(c):
        h=host(c["url"])
        t=" "+norm(c["title"])+" "
        if not any(x in h for x in RULES[4][2]):return False
        return any(x in t for x in work_terms) or (
            any(x in h for x in ("olhardigital","canaltech","tecnoblog","itforum")) and any(x in t for x in tech_terms))
    extra=sorted((c for c in candidates if market_candidate(c) and c not in ranked[4]),
                 key=lambda c:sum(x in norm(c["title"]) for x in work_terms),reverse=True)[:45]
    ranked[4].extend(extra)
    # Curiosidade: ampliar temas e fontes editoriais ja coletadas, sem relaxar a verificacao factual.
    curiosity_terms=("animal","oceano","universo","lua","sol","fosse","especie","evolucao","inseto","floresta","vulcao","geologia","cerebro","memoria","invento","origem","misterio","recorde","antigo","arqueolog","cientific","experimento","fenomeno","biodiversidade","paleontolog","dinossauro","curiosidade")
    curiosity_extra=sorted((c for c in candidates if c not in ranked[11] and any(t in norm(c["title"]) for t in curiosity_terms)),key=lambda c:sum(t in norm(c["title"]) for t in curiosity_terms),reverse=True)[:40]
    ranked[11].extend(curiosity_extra)
    urls={c["url"]:c for items in ranked.values() for c in items}
    print("CANDIDATOS",len(candidates),"PAGINAS_A_LER",len(urls),flush=True)
    with cf.ThreadPoolExecutor(max_workers=8) as pool:
        extracted={c["url"]:a for c,a in zip(urls.values(),pool.map(extract,urls.values())) if a}
    sections={}
    for idx in (10,4,5,8,3,9,6,11,2,1,0):
        need=RULES[idx][0]
        actual=[]
        candidates_for_section=ranked[idx]
        if idx in (8,10):
            candidates_for_section=sorted(candidates_for_section,key=lambda c:activity_location(
                c["url"],c["title"],extracted.get(c["url"],{}).get("texto","")),reverse=True)
        for c in candidates_for_section:
            a=extracted.get(c["url"])
            if not a or any(duplicate(a,b) for b in used):continue
            if already_announced(a,history) or (idx in (8,10) and already_announced(a,events)):
                continue
            if idx==4:
                market_text=" "+norm(a["titulo"]+" "+a["texto"][:4000])+" "
                if not any(x in market_text for x in tech_terms) or not any(x in market_text for x in work_terms):continue
            if idx==5 and not any(t in norm(a["titulo"]+" "+a["texto"][:2000]) for t in RULES[5][1]):continue
            if idx in (8,10) and not activity_location(a["url"],a["titulo"],a["texto"]):continue
            actual.append(a)
            if len(actual)<=need: used.append(a)
            if len(actual)>=need+5:break
        if idx==11 and not actual:
            # Ultimo recurso: reportagem factual ja extraida, com tema interessante no corpo.
            for a in extracted.values():
                if any(duplicate(a,b) for b in used) or already_announced(a,history):continue
                if not any(t in norm(a["titulo"]+" "+a["texto"][:4000]) for t in curiosity_terms+RULES[11][1]):continue
                actual.append(a)
                used.append(a)
                print("CURIOSIDADE_FALLBACK",a["url"],flush=True)
                break
        sections[idx]={"titulo":TITLES[idx],"quantidade":need,"noticias":actual}
        print("EDITORIA",TITLES[idx],"CANDIDATOS_VERIFICADOS",len(actual),"MINIMO",need,flush=True)
    sections[7]={"titulo":TITLES[7],"quantidade":0,"noticias":[]}
    forecast=weather()
    if len(forecast)!=2 or [x["data"] for x in forecast]!=[DAY.isoformat(),(DAY+dt.timedelta(days=1)).isoformat()]:
        raise RuntimeError("Previsao sem as duas datas corretas")
    data={"dia":DAY.isoformat(),"secoes":[sections[i] for i in range(12)],"previsao":forecast}
    (ROOT/"fontes.json").write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding="utf-8")
    shortage=[s["titulo"] for s in data["secoes"] if s["quantidade"] and s["titulo"]!=TITLES[10] and not s["noticias"]]
    if shortage: raise RuntimeError("Fontes completas insuficientes: "+", ".join(shortage))
    print("FONTES_V2_OK",sum(len(s["noticias"]) for s in data["secoes"]),flush=True)

if __name__=="__main__":main()
