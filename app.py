import hashlib
import hmac
import io
import json
import os
import secrets
import sqlite3
import uuid
from contextlib import asynccontextmanager, contextmanager
from pathlib import Path
from typing import Literal

from docx import Document
from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pypdf import PdfReader

from engine import Issue, analyze, providers, usable_price

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")
DB = Path(os.getenv("CAREERPILOT_DB", str(ROOT / "data" / "careerpilot.sqlite3")))
KEY = os.getenv("SESSION_SECRET") or secrets.token_hex(32)
COOKIE_SECURE = os.getenv("COOKIE_SECURE") == "1"
MAX_UPLOAD = 2 * 1024 * 1024


@contextmanager
def database():
    connection = sqlite3.connect(DB)
    connection.row_factory = sqlite3.Row
    try:
        with connection:
            yield connection
    finally:
        connection.close()


@asynccontextmanager
async def lifespan(app):
    DB.parent.mkdir(parents=True, exist_ok=True)
    with database() as connection:
        connection.executescript("""
        CREATE TABLE IF NOT EXISTS reports (
          id TEXT PRIMARY KEY, owner TEXT NOT NULL, fingerprint TEXT NOT NULL,
          result TEXT, trace TEXT NOT NULL, state TEXT NOT NULL,
          created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, saved TEXT
        );
        CREATE UNIQUE INDEX IF NOT EXISTS one_save
          ON reports(owner, fingerprint) WHERE state = 'saved';
        CREATE TABLE IF NOT EXISTS audit (
          id INTEGER PRIMARY KEY, report_id TEXT NOT NULL, event TEXT NOT NULL,
          created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        """)
    yield


app = FastAPI(title="CareerPilot AI", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")


def signature(owner):
    return hmac.new(KEY.encode(), owner.encode(), "sha256").hexdigest()


def session(request):
    owner, _, token = request.cookies.get("careerpilot", "").partition(".")
    if not owner or not hmac.compare_digest(token, signature(owner)):
        raise HTTPException(401, "Reload the dashboard to initialize your session.")
    return owner


def audit(connection, report_id, event):
    connection.execute("INSERT INTO audit(report_id,event) VALUES (?,?)", (report_id, json.dumps(event)))


@app.get("/")
def home(request: Request):
    response = FileResponse(ROOT / "static" / "index.html", headers={"Cache-Control": "no-store"})
    try:
        session(request)
    except HTTPException:
        owner = uuid.uuid4().hex
        response.set_cookie("careerpilot", owner + "." + signature(owner), httponly=True,
                            secure=COOKIE_SECURE, samesite="lax", max_age=30 * 86400)
    return response


@app.get("/api/config")
def config():
    routes = [provider.name for provider in providers() if usable_price(provider)]
    return {"ai_ready": len(routes) >= 2, "providers": routes}


def read_resume(upload):
    contents = upload.file.read(MAX_UPLOAD + 1)
    if len(contents) > MAX_UPLOAD:
        raise Issue("Use a file smaller than 2 MB.", 413)
    extension = Path(upload.filename or "").suffix.lower()
    if extension not in (".txt", ".pdf", ".docx"):
        raise Issue("Choose a TXT, PDF or DOCX file.", 415)
    try:
        if extension == ".txt":
            result = contents.decode("utf-8-sig")
        elif extension == ".pdf":
            pdf = PdfReader(io.BytesIO(contents))
            if len(pdf.pages) > 20:
                raise Issue("Use a PDF with at most 20 pages.", 413)
            result = "\n".join(page.extract_text() or "" for page in pdf.pages)
        else:
            from zipfile import ZipFile
            with ZipFile(io.BytesIO(contents)) as archive:
                if sum(entry.file_size for entry in archive.infolist()) > 12 * MAX_UPLOAD:
                    raise Issue("The DOCX expands beyond the processing limit.", 413)
            doc = Document(io.BytesIO(contents))
            result = "\n".join([p.text for p in doc.paragraphs] +
                               [cell.text for table in doc.tables for row in table.rows for cell in row.cells])
    except Issue:
        raise
    except Exception as exc:
        raise Issue("Could not read the file. Paste the resume text or choose a readable document.") from exc
    if not result.strip():
        raise Issue("No readable text found. Paste the resume text. Scanned images require OCR first.")
    return result


@app.post("/api/analyze")
def run(request: Request, resume: str = Form(""), job: str = Form(""),
        mode: Literal["demo", "ai"] = Form("demo"), file: UploadFile | None = File(None)):
    owner = session(request)
    report_id = uuid.uuid4().hex
    trace = []
    try:
        if file and file.filename:
            if resume.strip():
                raise Issue("Use one resume source. Clear the pasted text or remove the file.")
            resume = read_resume(file)
            trace.append({"stage": "Text extraction", "status": Path(file.filename).suffix.lower()})
        fingerprint = hashlib.sha256(json.dumps([mode, resume.strip(), job.strip()]).encode()).hexdigest()
        with database() as connection:
            prior = connection.execute(
                "SELECT * FROM reports WHERE owner=? AND fingerprint=? AND state='saved'",
                (owner, fingerprint)).fetchone()
        if prior:
            with database() as connection:
                audit(connection, prior["id"], {"stage": "Cache", "status": "owner's saved report reused"})
            return report_detail(prior)
        result = analyze(resume, job, mode, trace)
        state = "review" if result["review"] else "draft"
    except Issue as exc:
        trace.append({"stage": "Stopped", "status": exc.message})
        with database() as connection:
            connection.execute("INSERT INTO reports(id,owner,fingerprint,trace,state) VALUES (?,?,?,?,?)",
                               (report_id, owner, "", json.dumps(trace), "failed"))
            for event in trace:
                audit(connection, report_id, event)
        return JSONResponse({"message": exc.message, "trace": trace, "id": report_id}, status_code=exc.status)
    with database() as connection:
        connection.execute("INSERT INTO reports(id,owner,fingerprint,result,trace,state) VALUES (?,?,?,?,?,?)",
                           (report_id, owner, fingerprint, json.dumps(result), json.dumps(trace), state))
        for event in trace:
            audit(connection, report_id, event)
    return {"id": report_id, "result": result, "trace": trace, "state": state}


def report_detail(row):
    return {"id": row["id"], "state": row["state"], "created": row["created"],
            "result": json.loads(row["result"]), "trace": json.loads(row["trace"])}


@app.post("/api/reports/{report_id}/save")
def save(report_id: str, request: Request):
    owner = session(request)
    with database() as connection:
        connection.execute("BEGIN IMMEDIATE")
        row = connection.execute("SELECT * FROM reports WHERE id=? AND owner=?", (report_id, owner)).fetchone()
        if row is None:
            raise HTTPException(404, "Report unavailable.")
        if row["state"] == "saved":
            return report_detail(row)
        if row["state"] != "draft":
            raise HTTPException(409, "Only validated drafts can be saved. Resolve review items and rerun.")
        prior = connection.execute(
            "SELECT * FROM reports WHERE owner=? AND fingerprint=? AND state='saved'",
            (owner, row["fingerprint"])).fetchone()
        if prior:
            audit(connection, prior["id"], {"stage": "Database", "status": "duplicate save prevented"})
            return report_detail(prior)
        trace = json.loads(row["trace"])
        event = {"stage": "Database", "status": "saved after owner confirmation"}
        trace.append(event)
        connection.execute("UPDATE reports SET state='saved', saved=CURRENT_TIMESTAMP, trace=? WHERE id=?",
                           (json.dumps(trace), report_id))
        audit(connection, report_id, event)
        return {"id": report_id, "state": "saved", "result": json.loads(row["result"]), "trace": trace}


@app.get("/api/reports")
def history(request: Request):
    with database() as connection:
        rows = connection.execute(
            "SELECT * FROM reports WHERE owner=? AND state='saved' ORDER BY saved DESC, rowid DESC LIMIT 30",
            (session(request),)).fetchall()
        return [report_detail(row) for row in rows]


@app.get("/health")
def health():
    with database() as connection:
        connection.execute("SELECT 1 FROM reports LIMIT 1")
    return {"status": "ok"}
