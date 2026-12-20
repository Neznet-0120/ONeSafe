"""Compare speech recognition on our own Tajik / Russian-mix voice messages.

    python scripts/asr_compare.py asr_samples/            # every provider that has a key in .env
    python scripts/asr_compare.py asr_samples/ --only gemini,assemblyai

Put recordings (.ogg/.oga/.mp3/.m4a/.wav/.webm) in a folder. For each recording you may add a text file
with the same name and `.txt` — what was really said; then word and character error rates are computed.
The folder holds people's voices: it is git-ignored, keep it that way.

Keys (backend/.env; a provider without a key is skipped):
    GEMINI_API_KEY        Gemini, the old one-line prompt and the new prompt with context, per model
    ASSEMBLYAI_API_KEY    AssemblyAI ($50 free credit)
    ELEVENLABS_API_KEY    ElevenLabs Scribe (free plan: ~30 min / month)
    GROQ_API_KEY          Whisper large-v3 on Groq (free tier)

Output: a table on screen, plus asr_report.md and asr_report.json next to the recordings.
Never prints keys. Audio goes to the providers named above, nowhere else.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import sys
import time
import unicodedata
from dataclasses import asdict, dataclass
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import settings  # loads backend/.env

AUDIO_EXT = {".ogg": "audio/ogg", ".oga": "audio/ogg", ".opus": "audio/ogg", ".mp3": "audio/mpeg",
             ".m4a": "audio/mp4", ".wav": "audio/wav", ".webm": "audio/webm", ".flac": "audio/flac"}  # fmt: skip
TIMEOUT = 90  # seconds per provider and recording

GEMINI_OLD_PROMPT = (
    "Transcribe this voice message verbatim in its original language (Tajik, Russian or other). "
    "Return only the transcript text, nothing else."
)

GEMINI_NEW_PROMPT = """Ты расшифровываешь голосовое сообщение для сервиса, который защищает трудовых мигрантов из Таджикистана от фальшивых вакансий.

Кто говорит: обычно таджик, часто разговорным («уличным») таджикским, с русскими словами вперемешку, иногда на улице или в шуме. Иногда это пересказ разговора с посредником или вербовщиком.
О чём: работа за рубежом (Россия, Москва, Корея, Дубай, Казахстан, Турция), зарплата, деньги, предоплата, документы, виза, патент, билет, договор, номер карты или телефона.

Частые слова: кор (работа), ҷой (место), корт (карта), пул (деньги), пешпардохт (предоплата), маош (зарплата), шартнома (договор), шиноснома (паспорт), раводид (виза), Маскав (Москва), Русия, ака, бародар, оформление, патент, склад, стройка, вахта, сомонӣ, рубль, доллар.

Правила:
- Записывай ТОЛЬКО то, что действительно звучит в записи. Список слов выше — лишь подсказка, как правильно писать услышанное; никогда не добавляй слова и фразы, которых нет в записи.
- Ответ [нет речи] — только если в записи вообще нет человеческого голоса (тишина, гудок, музыка). Если голос есть, даже тихий или с шумом, — запиши всё, что можно разобрать.
- Особенно точно записывай числа: номер телефона цифра за цифрой (+992 93 …), суммы (85 тысяч → 85 тысяч, 1500 долларов → 1500 долларов). Не округляй и не угадывай цифры.
- Пиши дословно. Таджикские слова — таджикской кириллицей с буквами ҳ қ ҷ ғ ӯ ӣ; русские слова — по-русски. Не переводи и не «превращай» таджикскую речь в похожие русские слова.
- Числа пиши цифрами (3000, +992 93 …).
- Неразборчивое место отметь [неразборчиво], не выдумывай.
- Верни только текст расшифровки."""


@dataclass
class Row:
    file: str
    provider: str
    text: str
    seconds: float
    error: str | None = None
    wer: float | None = None
    cer: float | None = None
    nums: float | None = None  # share of the reference numbers (amounts, phone) heard exactly


# ---------------------------------------------------------------- metrics


def normalize(s: str) -> str:
    s = unicodedata.normalize("NFC", s.lower()).replace("ё", "е")
    s = re.sub(r"\[неразборчиво\]", " ", s)
    s = re.sub(r"[^\w\s]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _edits(a: list, b: list) -> int:
    prev = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        cur = [i]
        for j, y in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (x != y)))
        prev = cur
    return prev[-1]


def numbers(s: str) -> list[str]:
    """Numbers as digit strings: '+992 93 555 66 70' → one number, '1.500' / '1 500' → '1500'."""
    s = re.sub(r"(?<=\d)[\s.,](?=\d)", "", s)
    return re.findall(r"\d+", s)


def number_score(ref: str, hyp: str) -> float | None:
    want = numbers(ref)
    if not want:
        return None
    have = numbers(hyp)
    return round(sum(1 for n in want if n in have) / len(want), 2)


def error_rates(ref: str, hyp: str) -> tuple[float, float]:
    r, h = normalize(ref), normalize(hyp)
    wer = _edits(r.split(), h.split()) / max(1, len(r.split()))
    cer = _edits(list(r), list(h)) / max(1, len(r))
    return round(wer, 3), round(cer, 3)


# ---------------------------------------------------------------- providers


async def gemini(data: bytes, mime: str, model: str, prompt: str) -> str:
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=settings.GEMINI_API_KEY)
    resp = await client.aio.models.generate_content(
        model=model,
        contents=[prompt, types.Part.from_bytes(data=data, mime_type=mime)],
        config=types.GenerateContentConfig(temperature=0.0),
    )
    return (resp.text or "").strip()


async def assemblyai(data: bytes, mime: str, http: httpx.AsyncClient) -> str:
    key = os.environ["ASSEMBLYAI_API_KEY"]
    base = "https://api.assemblyai.com/v2"
    h = {"authorization": key}
    up = await http.post(f"{base}/upload", headers=h, content=data)
    up.raise_for_status()
    body = {"audio_url": up.json()["upload_url"], "language_code": "tg"}
    r = await http.post(f"{base}/transcript", headers=h, json=body)
    if r.status_code >= 400:  # language not accepted with this model: let it detect
        body = {"audio_url": body["audio_url"], "language_detection": True}
        r = await http.post(f"{base}/transcript", headers=h, json=body)
    r.raise_for_status()
    tid = r.json()["id"]
    for _ in range(TIMEOUT):
        await asyncio.sleep(1)
        s = (await http.get(f"{base}/transcript/{tid}", headers=h)).json()
        if s["status"] == "completed":
            lang = s.get("language_code")
            return (s.get("text") or "").strip() + (f"  ⟨{lang}⟩" if lang and lang != "tg" else "")
        if s["status"] == "error":
            raise RuntimeError(s.get("error") or "error")
    raise TimeoutError("no result in time")


async def elevenlabs(data: bytes, mime: str, http: httpx.AsyncClient, name: str) -> str:
    key = os.environ["ELEVENLABS_API_KEY"]
    last = ""
    for model in (os.environ.get("ELEVENLABS_STT_MODEL") or "scribe_v2,scribe_v1").split(","):
        r = await http.post(
            "https://api.elevenlabs.io/v1/speech-to-text",
            headers={"xi-api-key": key},
            data={"model_id": model.strip(), "language_code": "tgk"},
            files={"file": (name, data, mime)},
        )
        if r.status_code < 400:
            return (r.json().get("text") or "").strip()
        last = f"{r.status_code} {r.text[:200]}"
    raise RuntimeError(last)


async def groq(data: bytes, mime: str, http: httpx.AsyncClient, name: str) -> str:
    r = await http.post(
        "https://api.groq.com/openai/v1/audio/transcriptions",
        headers={"Authorization": f"Bearer {os.environ['GROQ_API_KEY']}"},
        data={"model": "whisper-large-v3", "language": "tg", "temperature": "0", "response_format": "json"},
        files={"file": (name, data, mime)},
    )
    if r.status_code >= 400:
        raise RuntimeError(f"{r.status_code} {r.text[:200]}")
    return (r.json().get("text") or "").strip()


def providers(only: set[str] | None) -> list[tuple[str, object]]:
    out: list[tuple[str, object]] = []
    if settings.GEMINI_API_KEY:
        # ASR_GEMINI_MODELS=gemini-2.5-flash,gemini-2.5-pro to try other models than the server's chain
        models = (os.environ.get("ASR_GEMINI_MODELS") or ",".join(settings.LLM_MODELS)).split(",")
        for model in (m.strip() for m in models if m.strip()):
            for tag, prompt in (("old", GEMINI_OLD_PROMPT), ("new", GEMINI_NEW_PROMPT)):
                out.append((f"gemini:{model}:{tag}", lambda d, m, http, n, mo=model, pr=prompt: gemini(d, m, mo, pr)))
    if os.environ.get("ASSEMBLYAI_API_KEY"):
        out.append(("assemblyai", lambda d, m, http, n: assemblyai(d, m, http)))
    if os.environ.get("ELEVENLABS_API_KEY"):
        out.append(("elevenlabs", elevenlabs))
    if os.environ.get("GROQ_API_KEY"):
        out.append(("groq:whisper-large-v3", groq))
    if only:
        out = [(n, f) for n, f in out if n.split(":")[0] in only]
    return out


# ---------------------------------------------------------------- run


def load_env() -> None:
    """app.config reads only the variables it knows; load the other keys from backend/.env too."""
    env = Path(__file__).resolve().parents[1] / ".env"
    if not env.exists():
        return
    for line in env.read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))
    if not os.environ.get("ELEVENLABS_API_KEY") and os.environ.get("EVENLABS_API_KEY"):  # a common typo
        os.environ["ELEVENLABS_API_KEY"] = os.environ["EVENLABS_API_KEY"]


async def run(folder: Path, only: set[str] | None) -> list[Row]:
    files = sorted(p for p in folder.iterdir() if p.suffix.lower() in AUDIO_EXT)
    provs = providers(only)
    if not files:
        sys.exit(f"No recordings in {folder} ({', '.join(AUDIO_EXT)})")
    if not provs:
        sys.exit("No provider has a key in backend/.env")
    print(f"{len(files)} recordings × {len(provs)} providers: {', '.join(n for n, _ in provs)}\n")
    rows: list[Row] = []
    async with httpx.AsyncClient(timeout=TIMEOUT) as http:
        for f in files:
            data, mime = f.read_bytes(), AUDIO_EXT[f.suffix.lower()]
            ref_file = f.with_suffix(".txt")
            if not ref_file.exists():  # 01.ogg ↔ 01_tg_toza_maskav.txt
                ref_file = next(iter(sorted(folder.glob(f"{f.stem}_*.txt"))), ref_file)
            ref = ref_file.read_text(encoding="utf-8").strip() if ref_file.exists() else None
            print(f"── {f.name}" + (f"\n   сказано: {ref}" if ref else ""))
            for name, fn in provs:
                t0 = time.monotonic()
                try:
                    text, err = await asyncio.wait_for(fn(data, mime, http, f.name), TIMEOUT), None
                except Exception as exc:  # one provider failing must not stop the comparison
                    text, err = "", f"{type(exc).__name__}: {str(exc)[:200]}"
                row = Row(f.name, name, text, round(time.monotonic() - t0, 1), err)
                if ref and not err:
                    row.wer, row.cer = error_rates(ref, text)
                    row.nums = number_score(ref, text)
                rows.append(row)
                score = f" WER {row.wer:.0%} CER {row.cer:.0%}" if row.wer is not None else ""
                score += f" числа {row.nums:.0%}" if row.nums is not None else ""
                print(f"   {name:<34} {row.seconds:>5}s{score}  {err or text}")
            print()
    return rows


def report(rows: list[Row], folder: Path) -> None:
    (folder / "asr_report.json").write_text(
        json.dumps([asdict(r) for r in rows], ensure_ascii=False, indent=2), encoding="utf-8"
    )
    lines = ["# Сравнение распознавания речи", "", "## Итог (средние по записям с эталонным текстом)", "",
             "| Сервис | WER | CER | Числа | Время, с | Ошибок |", "|---|---|---|---|---|---|"]  # fmt: skip
    for name in dict.fromkeys(r.provider for r in rows):
        rs = [r for r in rows if r.provider == name]
        scored = [r for r in rs if r.wer is not None]
        wer = f"{sum(r.wer for r in scored) / len(scored):.0%}" if scored else "—"
        cer = f"{sum(r.cer for r in scored) / len(scored):.0%}" if scored else "—"
        numd = [r for r in scored if r.nums is not None]
        nums = f"{sum(r.nums for r in numd) / len(numd):.0%}" if numd else "—"
        secs = sum(r.seconds for r in rs) / len(rs)
        lines.append(f"| {name} | {wer} | {cer} | {nums} | {secs:.1f} | {sum(1 for r in rs if r.error)} |")
    lines += ["", "## По записям", ""]
    for fname in dict.fromkeys(r.file for r in rows):
        lines += [f"### {fname}", "", "| Сервис | WER | Текст |", "|---|---|---|"]
        for r in (r for r in rows if r.file == fname):
            text = (r.error or r.text).replace("|", "/").replace("\n", " ")
            lines.append(f"| {r.provider} | {'' if r.wer is None else f'{r.wer:.0%}'} | {text} |")
        lines.append("")
    (folder / "asr_report.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"Отчёт: {folder / 'asr_report.md'}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder", type=Path)
    ap.add_argument("--only", help="comma list: gemini,assemblyai,elevenlabs,groq")
    args = ap.parse_args()
    load_env()
    only = {x.strip() for x in args.only.split(",")} if args.only else None
    rows = asyncio.run(run(args.folder, only))
    report(rows, args.folder)


if __name__ == "__main__":
    main()
