"""Assina os arquivos efetivamente validados e o audio, sem permitir edicao reduzida."""
import hashlib
import json
from pathlib import Path
from mutagen.mp3 import MP3
from qa_v2 import TITLES, edition_errors

root=Path("radar-auto/output")
mp3=Path("radar-audio/output/Radar_Diario.mp3")
meta_path=root/"metadata.json"
meta=json.loads(meta_path.read_text(encoding="utf-8"))
if meta.get("quality_gate")!="radar-v2-text-approved" or meta.get("complete") is not True:
    raise RuntimeError("Texto nao aprovado")
journal=root/f"Jornal_{meta['date']}.txt"
raw=journal.read_bytes()
text=raw.decode("utf-8")
written,marker,rest=text.partition("ROTEIRO_AUDIO_INICIO\n")
spoken,finish,tail=rest.partition("\nROTEIRO_AUDIO_FIM")
if not marker or not finish or tail.strip():raise RuntimeError("Marcadores invalidos")
errors=edition_errors(written,spoken.strip())
if errors:raise RuntimeError("; ".join(errors))
if meta["article_count"]!=len(meta["reviewed_articles"]) or any(x["revisado"] is not True for x in meta["reviewed_articles"]):
    raise RuntimeError("Auditoria factual incompleta")
if {a["editoria"] for a in meta["reviewed_articles"]}!=set(TITLES)-{TITLES[7]}:
    raise RuntimeError("Auditoria sem cobertura de todas as editorias")
duration=MP3(mp3).info.length
if not 240<=duration<=1200:raise RuntimeError(f"Duracao invalida: {duration}")
data=mp3.read_bytes()
if len(data)<150000 or len(data)>20000000:raise RuntimeError("Tamanho de audio invalido")
meta.update(quality_gate="radar-v2-approved",audio_seconds=round(duration,2),
            journal_sha256=hashlib.sha256(raw).hexdigest(),
            audio_sha256=hashlib.sha256(data).hexdigest())
meta_path.write_text(json.dumps(meta,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
print("APROVACAO_FINAL_V2",meta["date"],meta["narration_words"],meta["article_count"],meta["audio_seconds"],flush=True)
