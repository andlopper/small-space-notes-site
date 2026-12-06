"""Coleta noticias publicadas recentemente; nenhuma API paga e nenhuma credencial."""
import email.utils
import html
import json
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

TZ = ZoneInfo("America/Sao_Paulo")
TODAY = datetime.now(TZ).date().isoformat()
ROOT = Path("radar-auto/output")
ROOT.mkdir(parents=True, exist_ok=True)
HEADINGS = [
 ("BRASIL E MUNDO", 3, 250, ["mundo política internacional when:1d", "guerra diplomacia ONU Reuters when:1d"]),
 ("POLÍTICA", 3, 215, ["Congresso Brasil governo oposição STF when:1d", "Câmara Senado Brasília política when:1d"]),
 ("ECONOMIA E INVESTIMENTOS", 3, 210, ["economia Brasil inflação juros dólar IBGE when:1d", "mercado financeiro bolsa Brasil when:1d"]),
 ("TECNOLOGIA E INTELIGÊNCIA ARTIFICIAL", 4, 325, ["inteligência artificial tecnologia OpenAI Google Microsoft when:1d", "cibersegurança tecnologia Brasil IA when:1d"]),
 ("MERCADO DE TECNOLOGIA E EMPREGOS", 3, 165, ["mercado tecnologia empregos TI Brasil when:2d", "trabalho empresas tecnologia desenvolvedores when:2d"]),
 ("PELOTAS E REGIÃO SUL DO RS", 4, 280, ["Pelotas prefeitura cidade when:1d", "Pelotas UFPel Rio Grande desenvolvimento when:2d"]),
 ("CIÊNCIA E SAÚDE", 3, 195, ["ciência saúde pesquisa vacina when:1d", "Agência Brasil saúde pesquisa ciência when:1d"]),
 ("PREVISÃO DO TEMPO EM PELOTAS", 0, 65, []),
 ("ENTRETENIMENTO E CULTURA", 3, 215, ["Pelotas agenda eventos teatro rock shows when:2d", "cultura música cinema lançamentos Brasil when:1d"]),
 ("ESPORTES", 3, 295, ["Sport Club Internacional Colorado futebol when:1d", "esportes Brasil futebol vôlei tênis resultados when:1d"]),
 ("AGENDA", 3, 120, ["Pelotas prefeitura inscrições prazo serviço concurso when:2d", "Pelotas UFPel calendário atividade comunidade when:2d"]),
 ("CURIOSIDADE", 2, 115, ["curiosidade história ciência descoberta museu when:2d", "curiosidades astronomia história pesquisa when:2d"])
]

def fetch_bytes(url, timeout=25):
    req=urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0 (compatible; RadarDiario/1.0)"})
    with urllib.request.urlopen(req,timeout=timeout) as resp:
        return resp.read()

def rss(query):
    url="https://news.google.com/rss/search?"+urllib.parse.urlencode({"q":query,"hl":"pt-BR","gl":"BR","ceid":"BR:pt-419"})
    try:
        root=ET.fromstring(fetch_bytes(url))
    except Exception as exc:
        print(f"RSS_FALHA query={query}: {type(exc).__name__}: {str(exc)[:130]}",flush=True)
        return []
    now=datetime.now(timezone.utc)
    items=[]
    for item in root.findall("./channel/item"):
        raw_title=html.unescape((item.findtext("title") or "").strip())
        source=item.find("source")
        publisher=(source.text or "Veículo não identificado").strip() if source is not None else "Veículo não identificado"
        # Remover atribuição de veículo repetida pelo agregador.
        title=raw_title.rsplit(" - "+publisher,1)[0].strip()
        link=(item.findtext("link") or "").strip()
        try:
            published=email.utils.parsedate_to_datetime(item.findtext("pubDate") or "")
            if published.tzinfo is None:
                published=published.replace(tzinfo=timezone.utc)
        except Exception:
            continue
        age=now-published.astimezone(timezone.utc)
        if age<timedelta(hours=-2) or age>timedelta(hours=80):
            continue
        if len(title)<18 or not link.startswith("https://"):
            continue
        items.append({"titulo":title,"veiculo":publisher,"publicado":published.astimezone(TZ).isoformat(timespec="minutes"),"url":link})
    return items

def weather():
    url="https://api.open-meteo.com/v1/forecast?"+urllib.parse.urlencode({
       "latitude":-31.7719,"longitude":-52.3425,
       "daily":"temperature_2m_max,temperature_2m_min,precipitation_probability_max,weather_code",
       "timezone":"America/Sao_Paulo","forecast_days":2
    })
    try:
        data=json.loads(fetch_bytes(url).decode())
        d=data["daily"]
        descriptions={0:"céu limpo",1:"céu pouco nublado",2:"parcialmente nublado",3:"céu nublado",45:"névoa",48:"nevoeiro",51:"garoa",53:"garoa",55:"garoa intensa",61:"chuva fraca",63:"chuva",65:"chuva forte",80:"pancadas de chuva",81:"pancadas de chuva",82:"pancadas intensas",95:"trovoadas",96:"trovoadas"}
        rows=[]
        for i in range(min(2,len(d["time"]))):
            rows.append({"data":d["time"][i],"min":round(d["temperature_2m_min"][i]),"max":round(d["temperature_2m_max"][i]),"chuva":d["precipitation_probability_max"][i],"ceu":descriptions.get(d["weather_code"][i],"condições variáveis")})
        return rows
    except Exception as e:
        print("TEMPO_INDISPONIVEL",type(e).__name__,str(e)[:160],flush=True)
        return []

def main():
    used=set()
    sections=[]
    for heading,count,target,queries in HEADINGS:
        selected=[]
        for query in queries:
            for a in rss(query):
                key=re.sub(r"\W+","",a["titulo"].lower())[:90]
                if key in used:
                    continue
                # Mesma notícia pode aparecer em buscas diferentes.
                if any(len(set(a["titulo"].lower().split()) & set(b["titulo"].lower().split()))/max(1,len(set(a["titulo"].lower().split()))) > .72 for b in selected):
                    continue
                used.add(key)
                selected.append(a)
                if len(selected)>=count:
                    break
            if len(selected)>=count:
                break
        sections.append({"titulo":heading,"meta_palavras":target,"noticias":selected})
        print("EDITORIA",heading,"NOTICIAS",len(selected),flush=True)
    data={"dia":TODAY,"coletado_em":datetime.now(TZ).isoformat(timespec="seconds"),"secoes":sections,"previsao":weather()}
    path=ROOT/"fontes.json"
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    if sum(len(s["noticias"]) for s in sections)<15:
        raise RuntimeError("Menos de 15 noticias confirmadas nos feeds; nao publicar edicao incompleta")
    print("FONTES_OK",sum(len(s["noticias"]) for s in sections),"ARTIGOS",flush=True)

if __name__=="__main__":
    main()
